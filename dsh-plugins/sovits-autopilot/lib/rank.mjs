export function artifactScore(quality) {
  if (!quality) return null
  if (!Number.isFinite(quality.silence_ratio) && !Number.isFinite(quality.peak_db) && quality.clipped !== true && quality.clipped !== false) return null
  let score = 1
  if (Number.isFinite(quality.silence_ratio)) score -= Math.min(0.6, quality.silence_ratio * 1.2)
  if (quality.clipped) score -= 0.5
  return Math.max(0, Number(score.toFixed(3)))
}

export function candidateScore(candidate) {
  const parts = []
  if (Number.isFinite(candidate.speaker_similarity)) parts.push([0.30, Math.max(0, Math.min(1, candidate.speaker_similarity))])
  if (Number.isFinite(candidate.naturalness)) parts.push([0.25, Math.max(0, Math.min(1, candidate.naturalness))])
  if (Number.isFinite(candidate.cer)) parts.push([0.20, Math.max(0, 1 - Math.min(1, candidate.cer))])
  if (Number.isFinite(candidate.artifact)) parts.push([0.15, candidate.artifact])
  if (Number.isFinite(candidate.prosody)) parts.push([0.10, Math.max(0, Math.min(1, candidate.prosody))])
  const weight = parts.reduce((sum, [w]) => sum + w, 0)
  if (weight === 0) return null
  return Number((parts.reduce((sum, [w, value]) => sum + w * value, 0) / weight).toFixed(4))
}

export function rankCandidates(candidates) {
  const scored = candidates.map((candidate) => ({ ...candidate, score: candidateScore(candidate) }))
  scored.sort((a, b) => (b.score ?? -1) - (a.score ?? -1))
  return scored
}
