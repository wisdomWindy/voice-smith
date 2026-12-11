const SENTENCE_END = /[。！？!?；;\n]/

/**
 * Split by paragraph/sentence boundaries, then pack into chunks of at most maxChars.
 * Returns at least one chunk for non-empty text.
 */
export function splitText(text, maxChars = 6000) {
  const input = String(text || '').trim()
  if (!input) return []
  if (input.length <= maxChars) return [input]
  const pieces = []
  let cursor = 0
  while (cursor < input.length) {
    let end = Math.min(input.length, cursor + maxChars)
    if (end < input.length) {
      let split = -1
      for (let index = end; index > cursor + Math.floor(maxChars * 0.5); index -= 1) {
        if (SENTENCE_END.test(input[index - 1])) {
          split = index
          break
        }
      }
      if (split > cursor) end = split
    }
    pieces.push(input.slice(cursor, end))
    cursor = end
  }
  return pieces
}

export function normalizeForCer(text) {
  return String(text || '')
    .toLowerCase()
    .replace(/[\s，。！？、；：,.!?;:"'“”‘’（）()《》【】\[\]—-]/g, '')
}

export function editDistance(a, b) {
  const left = Array.from(normalizeForCer(a))
  const right = Array.from(normalizeForCer(b))
  const rows = left.length + 1
  const cols = right.length + 1
  const dp = Array.from({ length: rows }, () => new Array(cols).fill(0))
  for (let i = 0; i < rows; i += 1) dp[i][0] = i
  for (let j = 0; j < cols; j += 1) dp[0][j] = j
  for (let i = 1; i < rows; i += 1) {
    for (let j = 1; j < cols; j += 1) {
      dp[i][j] = Math.min(
        dp[i - 1][j] + 1,
        dp[i][j - 1] + 1,
        dp[i - 1][j - 1] + (left[i - 1] === right[j - 1] ? 0 : 1),
      )
    }
  }
  return { distance: dp[left.length][right.length], length: right.length || 1 }
}
