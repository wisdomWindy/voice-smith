import { existsSync } from 'node:fs'
import { scoreSpeaker } from './score.mjs'
import { listVoices } from './api.mjs'

/**
 * Select an existing complete V4 voice only when the source reference and the
 * voice reference are acoustically close enough. This is a selection, not a
 * failure fallback: if the selected voice later fails, the run fails.
 */
export async function selectReusableVoice(config, plan) {
  const reference = plan.reference?.path
  if (!reference || !existsSync(reference)) return null
  let voices = []
  try {
    voices = await listVoices(config)
  } catch {
    return null
  }
  const candidates = voices.filter((voice) =>
    voice.id && voice.ref_audio_path && existsSync(voice.ref_audio_path)
    && voice.s1_model && existsSync(voice.s1_model)
    && voice.s2_model && existsSync(voice.s2_model))
  if (candidates.length === 0) return null

  const evaluated = []
  for (const voice of candidates) {
    const result = await scoreSpeaker(reference, voice.ref_audio_path, config)
    if (Number.isFinite(result.speaker_similarity)) {
      evaluated.push({
        voice_id: voice.id,
        name: voice.name,
        similarity: result.speaker_similarity,
        s1_model: voice.s1_model,
        s2_model: voice.s2_model,
        ref_audio_path: voice.ref_audio_path,
      })
    }
  }
  if (evaluated.length === 0) return null
  evaluated.sort((a, b) => b.similarity - a.similarity)
  const best = evaluated[0]
  const duration = plan.total_duration_sec || 0
  const threshold = plan.preference === 'best' ? 0.88 : 0.82
  const maxDuration = plan.preference === 'fast' ? 900 : 300
  if (best.similarity < threshold || duration > maxDuration) return null
  return {
    ...best,
    threshold,
    reason: `existing complete V4 voice similarity=${best.similarity} >= ${threshold}; source duration=${duration}s <= ${maxDuration}s`,
  }
}
