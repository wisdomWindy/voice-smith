import { recommendRank } from './hardware.mjs'
import { pickModelCandidates } from './models.mjs'

function totalDuration(sources) {
  return sources.reduce((sum, item) => sum + (Number(item.duration_sec) || 0), 0)
}

function recommendReference(sources, override) {
  if (override?.path) {
    return {
      mode: 'user_override',
      path: override.path,
      text: override.text || '',
      valid: override.valid !== false,
      reason: override.reason || 'user provided reference audio',
    }
  }
  const candidates = sources
    .filter((item) => item.status !== 'rejected' && item.status !== 'skipped')
    .sort((a, b) => {
      const aScore = (a.silence_ratio ?? 0) - Math.abs((a.duration_sec || 0) - 8) / 100
      const bScore = (b.silence_ratio ?? 0) - Math.abs((b.duration_sec || 0) - 8) / 100
      return aScore - bScore
    })
  const selected = candidates[0]
  if (!selected) {
    return { mode: 'none', path: null, text: '', valid: false, reason: 'no usable source audio' }
  }
  return {
    mode: 'auto',
    path: selected.path,
    text: '',
    valid: true,
    reason: 'selected the cleanest usable source; clip to 3-10s before inference',
  }
}

function cleanupAdvice(sources) {
  const flags = sources.flatMap((item) => item.reasons || [])
  const unknown = sources.some((item) => item.has_accompaniment === 'unknown' || item.reverb_score === 'unknown')
  return {
    vocal_separation: 'recommended_by_current_pipeline',
    dereverb: unknown ? 'unknown' : 'review',
    deecho: 'unknown',
    confidence: 'low',
    reasons: flags.length ? flags : ['no strong cleanup signal detected'],
    note: 'M1 only has signal-level heuristics; accompaniment/reverb classification is deferred to the analysis model.',
  }
}

function longTextAdvice(text) {
  const chars = (text || '').length
  if (chars <= 1000) {
    return { chars, needs_segmentation: false, recommended_chunk_chars: null, strategy: 'single' }
  }
  return {
    chars,
    needs_segmentation: true,
    recommended_chunk_chars: chars > 5000 ? 500 : 600,
    strategy: 'paragraph/sentence split; final chunk size is re-evaluated at inference time',
  }
}

function trainingAdvice(duration, hardware, rank) {
  if (hardware.training_feasibility === 'unsupported') {
    return {
      supported: false,
      rank: null,
      reason: hardware.reasons.join('; ') || 'no viable training configuration',
      action: 'notify user; offer preview or hardware guidance',
    }
  }
  let s2Epochs = 4
  let gptEpochs = 15
  if (duration > 900) {
    s2Epochs = 8
    gptEpochs = 25
  }
  return {
    supported: true,
    rank,
    s2_epochs: s2Epochs,
    gpt_epochs: gptEpochs,
    order: ['sovits', 'gpt'],
    reason: `duration=${Math.round(duration)}s; feasibility=${hardware.training_feasibility}; rank=${rank}`,
  }
}

export function buildPlan({ sources, text, goal, preference, referenceOverride, hardware, models, config }) {
  const duration = totalDuration(sources)
  const usable = sources.filter((item) => item.status !== 'rejected' && item.status !== 'skipped')
  const rank = recommendRank({ duration_sec: duration }, hardware)
  const training = trainingAdvice(duration, hardware, rank)
  const tooShort = duration < 60
  const rejected = usable.length === 0 || tooShort
  let status = 'ready'
  if (rejected) status = 'rejected'
  else if (!models.assets_ready) status = 'blocked_assets'
  else if (!training.supported) status = 'unsupported'
  else if (sources.some((item) => item.status === 'needs_cleanup')) status = 'needs_cleanup'

  return {
    plan_id: null,
    created_at: new Date().toISOString(),
    status,
    goal,
    preference,
    text: text || '',
    text_chars: (text || '').length,
    sources,
    total_duration_sec: Number(duration.toFixed(3)),
    cleanup: cleanupAdvice(sources),
    reference: recommendReference(sources, referenceOverride),
    models: {
      assets_ready: models.assets_ready,
      base: models.base,
      candidates: pickModelCandidates(models, { duration_sec: duration }),
      note: 'V4 only; no V5 routing.',
    },
    training,
    long_text: longTextAdvice(text),
    hardware,
    risks: [
      ...(hardware.training_feasibility === 'unsupported' ? ['current device cannot support training'] : []),
      ...(models.assets_ready ? [] : ['V4 base assets missing']),
      ...(rejected ? [tooShort ? 'total audio under 60s; full V4 training is not reliable' : 'no usable source audio'] : []),
      ...(sources.some((item) => item.status === 'needs_cleanup') ? ['cleanup is recommended before training'] : []),
    ],
    config: {
      workspace: config?.workspace || null,
      voiceSmithRoot: config?.voiceSmithRoot || null,
      maxTrainingMinutes: config?.maxTrainingMinutes || 0,
    },
  }
}
