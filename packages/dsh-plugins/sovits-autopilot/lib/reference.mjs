import { execFile } from 'node:child_process'
import { existsSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
const SCRIPT = resolve(HERE, '..', 'scripts', 'pick_reference.py')

function python(config) {
  if (config.pythonPath) return config.pythonPath
  return resolve(config.voiceSmithRoot || 'D:/program/voice-smith/VoiceSmith', 'runtime', 'python.exe')
}

function ffmpeg(config) {
  if (config.ffmpegPath) return config.ffmpegPath
  return resolve(config.voiceSmithRoot || 'D:/program/voice-smith/VoiceSmith', 'data', 'assets', 'bin', 'ffmpeg.exe')
}

export function pickReference(plan, config, root) {
  const source = (plan.sources || []).find((item) => item.status === 'usable' || item.status === 'needs_cleanup')
  if (!source) return Promise.resolve(plan.reference)
  const out = join(root, 'references', `${plan.plan_id}.wav`)
  return new Promise((resolvePromise) => {
    execFile(python(config), [SCRIPT, JSON.stringify({
      source: source.path,
      out,
      ffmpeg: ffmpeg(config),
      min_sec: 4,
      max_sec: 8,
    })], { timeout: 300000, windowsHide: true, maxBuffer: 4 * 1024 * 1024 }, (error, stdout, stderr) => {
      if (error) {
        resolvePromise({
          ...plan.reference,
          mode: 'auto_source',
          error: String(stderr || error.message).slice(-800),
          reason: 'reference picker failed; using the source file, clip it manually',
        })
        return
      }
      const lines = String(stdout || '').trim().split(/\r?\n/).filter(Boolean)
      for (let index = lines.length - 1; index >= 0; index -= 1) {
        try {
          const parsed = JSON.parse(lines[index])
          if (parsed && typeof parsed === 'object' && existsSync(parsed.path)) {
            resolvePromise({
              mode: 'auto_clip',
              path: parsed.path,
              text: '',
              valid: true,
              start_sec: parsed.start_sec,
              duration_sec: parsed.duration_sec,
              score: parsed.score,
              voiced_ratio: parsed.voiced_ratio,
              f0_std: parsed.f0_std,
              source: parsed.source,
              reason: 'selected the most voiced, stable, low-clipping 4-8s window',
            })
            return
          }
        } catch {}
      }
      resolvePromise({ ...plan.reference, mode: 'auto_source', reason: 'reference picker returned no clip' })
    })
  })
}
