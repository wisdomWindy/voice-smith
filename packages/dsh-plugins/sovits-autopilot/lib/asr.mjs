import { copyFileSync, mkdirSync, readFileSync } from 'node:fs'
import { basename, join } from 'node:path'
import { request } from './api.mjs'
import { editDistance } from './text.mjs'

function textFromList(listPath) {
  const content = readFileSync(listPath, 'utf8')
  const lines = content.split(/\r?\n/).filter(Boolean)
  if (lines.length === 0) return ''
  const parts = lines[0].split('|')
  return parts.slice(3).join('|').trim()
}

export async function scoreCer(config, audioPath, expected, workDir) {
  if (!audioPath || !expected) return { cer: null, error: 'missing audio or expected text' }
  const dir = join(workDir, 'asr')
  mkdirSync(dir, { recursive: true })
  const target = join(dir, basename(audioPath))
  try {
    copyFileSync(audioPath, target)
    const result = await request(config, '/api/v1/datasets/transcribe', {
      method: 'POST',
      body: { audio_dir: dir, language: 'zh', speaker: 'autopilot-score' },
      timeoutMs: 10 * 60_000,
    })
    const asrText = textFromList(result.list_path)
    const { distance, length } = editDistance(asrText, expected)
    return { cer: Number((distance / length).toFixed(4)), asr_text: asrText, list_path: result.list_path }
  } catch (error) {
    return { cer: null, error: error?.message || String(error) }
  }
}
