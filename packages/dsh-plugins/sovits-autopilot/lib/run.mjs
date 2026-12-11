import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  ApiError,
  cancelSynthesis,
  cancelTask,
  cancelTraining,
  createSynthesis,
  createTask,
  createTraining,
  getSynthesis,
  getTask,
  getTraining,
  health,
  publishTraining,
} from './api.mjs'
import { finishRun, getRun, hasRunning, isCancelled, listRuns, setStage, updateRun } from './jobs.mjs'
import { readPlan } from './store.mjs'
import { splitText } from './text.mjs'
import { concatAudio, measureAudio } from './audio-utils.mjs'
import { scoreProsody, scoreQuality, scoreSpeaker, scoreWordStress } from './score.mjs'
import { scoreCer } from './asr.mjs'
import { selectReusableVoice } from './selection.mjs'
import { artifactScore, rankCandidates } from './rank.mjs'

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

function coded(code, message) {
  return Object.assign(new Error(message), { code })
}

async function pollTraining(config, root, job, id) {
  while (true) {
    if (isCancelled(root, job.run_id)) {
      await cancelTraining(config, id).catch(() => {})
      throw coded('AUT-2102', 'cancelled')
    }
    const record = await getTraining(config, id)
    const status = record?.status
    updateRun(root, job.run_id, { training_id: id, training_status: status, training_detail: record?.detail || null })
    if (status === 'succeeded') return record
    if (status === 'failed') throw coded('AUT-2201', record?.detail || 'training failed')
    if (status === 'cancelled') throw coded('AUT-2102', 'cancelled')
    await sleep(config.pollMs || 5000)
  }
}

async function pollSynthesis(config, root, job, id) {
  while (true) {
    if (isCancelled(root, job.run_id)) {
      await cancelSynthesis(config, id).catch(() => {})
      throw coded('AUT-2102', 'cancelled')
    }
    const record = await getSynthesis(config, id)
    const status = record?.status
    updateRun(root, job.run_id, {
      synthesis_id: id,
      synthesis_status: status,
      synthesis_detail: record?.error || record?.detail || null,
      audio_path: record?.audio_path || null,
    })
    if (status === 'succeeded') return record
    if (status === 'failed') throw coded('AUT-2301', record?.error || 'synthesis failed')
    if (status === 'cancelled') throw coded('AUT-2102', 'cancelled')
    await sleep(config.pollMs || 5000)
  }
}

export async function executeRun({ root, job, plan, config }) {
  try {
    if (!plan || plan.status === 'rejected') throw coded('AUT-2007', 'plan is rejected; no usable source audio')
    if (plan.status === 'blocked_assets') throw coded('AUT-2009', 'V4 assets are missing')

    updateRun(root, job.run_id, { status: 'running', stage: 'preflight', started_at: new Date().toISOString(), progress: 1 })
    const status = await health(config)
    if (!status?.assets_ready) throw coded('AUT-2002', 'VoiceSmith assets are not ready')
    if (status?.mock) throw coded('AUT-2002', 'VoiceSmith engine is in mock mode')

    const selection = await selectReusableVoice(config, plan)
    let voiceId = null
    let prepared = null
    let training = null
    let trained = null
    if (selection) {
      setStage(root, job.run_id, 'reusing', 35)
      voiceId = selection.voice_id
      plan.model_selection = {
        strategy: 'reuse_existing',
        voice_id: selection.voice_id,
        voice_name: selection.name,
        speaker_similarity: selection.similarity,
        threshold: selection.threshold,
        reason: selection.reason,
      }
      updateRun(root, job.run_id, {
        model_strategy: 'reuse_existing',
        reused_voice_id: selection.voice_id,
        voice_id: selection.voice_id,
        voice_similarity: selection.similarity,
      })
    } else {
      if (plan.status === 'unsupported' || plan.training?.supported === false) {
        throw coded('AUT-2008', 'current device cannot support training; no sufficiently similar existing voice was selected')
      }
      setStage(root, job.run_id, 'preprocessing', 10)
      const task = await createTask(config, {
        kind: 'preprocess',
        title: `SoVITS Autopilot ${job.run_id}`,
        payload: {
          audio_paths: (plan.sources || []).filter((item) => item.status !== 'skipped' && item.status !== 'rejected').map((item) => item.path),
          language: plan.language || 'zh',
          speaker: 'autopilot',
          min_sec: 3,
        },
      })
      updateRun(root, job.run_id, { task_id: task.id })
      let taskRecord
      while (true) {
        if (isCancelled(root, job.run_id)) {
          await cancelTask(config, task.id).catch(() => {})
          throw coded('AUT-2102', 'cancelled')
        }
        taskRecord = await getTask(config, task.id)
        updateRun(root, job.run_id, {
          preprocess_status: taskRecord.status,
          preprocess_detail: taskRecord.detail || null,
        })
        if (taskRecord.status === 'succeeded') break
        if (taskRecord.status === 'failed') throw coded('AUT-2200', taskRecord.detail || 'preprocess failed')
        if (taskRecord.status === 'cancelled') throw coded('AUT-2102', 'cancelled')
        await sleep(config.pollMs || 5000)
      }
      prepared = taskRecord.result
      if (!prepared?.list_path) throw coded('AUT-2200', 'preprocess returned no dataset list')
      updateRun(root, job.run_id, { dataset_list: prepared.list_path, dataset_count: prepared.count })

      setStage(root, job.run_id, 'training', 35)
      training = await createTraining(config, {
        dataset_list: prepared.list_path,
        exp_name: `autopilot_${job.run_id.slice(-8)}`,
        s1_epochs: plan.training?.gpt_epochs || 15,
        s2_epochs: plan.training?.s2_epochs || 4,
        lora_rank: plan.training?.rank || 32,
        batch_size: 2,
        num_workers: 2,
        force: false,
      })
      trained = await pollTraining(config, root, job, training.id)
      updateRun(root, job.run_id, { training_stage: 'succeeded', s1_model: trained.s1_model, s2_model: trained.s2_model })

      setStage(root, job.run_id, 'publishing', 72)
      const published = await publishTraining(config, training.id)
      if (!published?.voice_id) throw coded('AUT-2202', 'training publish returned no voice_id')
      voiceId = published.voice_id
      plan.model_selection = {
        strategy: 'train_new',
        voice_id: voiceId,
        reason: 'no sufficiently similar complete existing voice was selected',
      }
      updateRun(root, job.run_id, { voice_id: voiceId, model_strategy: 'train_new' })
    }

    setStage(root, job.run_id, 'synthesizing', 82)
    if (!plan.text) throw coded('AUT-2300', 'text is empty')
    const candidateDefs = plan.text.length <= 2500
      ? [{ id: 'c1', sample_steps: 32 }, { id: 'c2', sample_steps: 24 }]
      : [{ id: 'c1', sample_steps: 32 }]
    const maxChunkChars = plan.text.length > 1000 ? 600 : 6000
    const evaluated = []
    for (const [candidateIndex, definition] of candidateDefs.entries()) {
      const chunks = splitText(plan.text, maxChunkChars)
      const chunkResults = []
      for (const [index, chunk] of chunks.entries()) {
        const synthesis = await createSynthesis(config, {
          text: chunk,
          voice_id: voiceId,
          params: {
            sample_steps: definition.sample_steps,
            text_split_method: 'cut1',
            speed: 1,
            volume: 100,
          },
        })
        const synthesized = await pollSynthesis(config, root, job, synthesis.job_id)
        chunkResults.push({ index, chars: chunk.length, synthesis_id: synthesis.job_id, audio_path: synthesized.audio_path || null })
        updateRun(root, job.run_id, {
          synthesis_ids: [...evaluated.flatMap((item) => item.chunk_results.map((chunk) => chunk.synthesis_id)), ...chunkResults.map((item) => item.synthesis_id)],
          progress: Math.round(82 + ((candidateIndex + (index + 1) / chunks.length) / candidateDefs.length) * 12),
        })
      }
      const audioPaths = chunkResults.map((item) => item.audio_path).filter(Boolean)
      if (audioPaths.length !== chunks.length) throw coded('AUT-2302', 'one or more synthesis chunks produced no audio')
      let candidateAudio = audioPaths[0]
      if (audioPaths.length > 1) {
        mkdirSync(join(root, 'runs', job.run_id), { recursive: true })
        candidateAudio = await concatAudio(audioPaths, join(root, 'runs', job.run_id, `${definition.id}.wav`), config)
      }
      const quality = await measureAudio(candidateAudio, config)
      const speaker = await scoreSpeaker(candidateAudio, plan.reference?.path, config)
      const natural = await scoreQuality(candidateAudio, config)
      const prosody = await scoreProsody(candidateAudio, plan.reference?.path, config)
      const asr = await scoreCer(config, candidateAudio, plan.text, join(root, 'runs', job.run_id))
      evaluated.push({
        id: definition.id,
        params: { sample_steps: definition.sample_steps, text_split_method: 'cut1' },
        chunk_results: chunkResults,
        audio_path: candidateAudio,
        quality,
        speaker_similarity: speaker.speaker_similarity ?? null,
        speaker_error: speaker.error || null,
        naturalness: natural.naturalness ?? null,
        prosody: prosody.score ?? null,
        prosody_metrics: prosody,
        quality_metrics: natural,
        quality_error: natural.error || null,
        cer: asr.cer ?? null,
        asr_error: asr.error || null,
        artifact: artifactScore(quality),
      })
    }
    const ranked = rankCandidates(evaluated)
    const best = ranked[0]
    if (!best) throw coded('AUT-2303', 'no synthesis candidate produced audio')
    const wordStress = await scoreWordStress(best.audio_path, plan.text, config)
    best.quality.word_stress = wordStress
    best.quality.degraded = false
    best.quality.approximate = true
    best.quality.naturalness = best.naturalness ?? null
    best.quality.prosody_score = best.prosody ?? null
    best.quality.prosody_metrics = best.prosody_metrics || null
    best.quality.quality_metrics = best.quality_metrics || null
    best.quality.note = 'Best available candidate by speaker similarity, SQUIM naturalness, CER, artifact score, and acoustic stress/intonation analysis.'
    const finished = finishRun(root, job.run_id, 'succeeded', {
      stage: 'succeeded',
      audio_path: best.audio_path,
    })
    const report = {
      run_id: job.run_id,
      plan_id: plan.plan_id,
      status: 'succeeded',
      created_at: new Date().toISOString(),
      plan,
      dataset: prepared,
      training: training
        ? { id: training.id, s1_model: trained.s1_model, s2_model: trained.s2_model, rank: plan.training?.rank || 32 }
        : null,
      model_selection: plan.model_selection,
      voice_id: voiceId,
      synthesis: {
        best_candidate_id: best.id,
        audio_path: best.audio_path,
        candidates: ranked,
      },
      quality: best.quality,
    }
    writeFileSync(join(root, 'runs', `${job.run_id}.report.json`), JSON.stringify(report, null, 2), 'utf8')
    return finished
  } catch (error) {
    const cancelled = error?.code === 'AUT-2102' || isCancelled(root, job.run_id)
    const failed = finishRun(root, job.run_id, cancelled ? 'cancelled' : 'failed', {
      stage: cancelled ? 'cancelled' : 'failed',
      error: error?.message || String(error),
      error_code: error?.code || 'AUT-5000',
    })
    const report = {
      run_id: job.run_id,
      plan_id: plan?.plan_id || null,
      status: cancelled ? 'cancelled' : 'failed',
      error: error?.message || String(error),
      error_code: error?.code || 'AUT-5000',
      plan,
      failed_at: new Date().toISOString(),
    }
    writeFileSync(join(root, 'runs', `${job.run_id}.report.json`), JSON.stringify(report, null, 2), 'utf8')
    return failed
  }
}

export function startRun({ root, job, plan, config }) {
  void executeRun({ root, job, plan, config }).finally(() => drainQueue(root, config))
  return getRun(root, job.run_id) || job
}

export function drainQueue(root, config) {
  if (hasRunning(root)) return null
  const next = listRuns(root)
    .filter((item) => item.status === 'queued')
    .sort((a, b) => (b.priority_score || 0) - (a.priority_score || 0) || String(a.updated_at).localeCompare(String(b.updated_at)))[0]
  if (!next) return null
  const plan = next.plan_path ? readPlan(root, next.plan_id) : null
  if (!plan) {
    finishRun(root, next.run_id, 'failed', { stage: 'failed', error: 'queued plan is missing', error_code: 'AUT-2104' })
    return drainQueue(root, config)
  }
  return startRun({ root, job: next, plan, config })
}
