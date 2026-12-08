import { execFile } from 'node:child_process'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
const SCRIPT = resolve(HERE, '..', 'scripts', 'analyze_cleanup.py')

function python(config) {
  if (config.pythonPath) return config.pythonPath
  return resolve(config.voiceSmithRoot || 'D:/program/voice-smith/VoiceSmith', 'runtime', 'python.exe')
}

export function analyzeCleanup(source, config = {}) {
  const path = source?.path
  if (!path) return Promise.resolve(null)
  return new Promise((resolvePromise) => {
    execFile(python(config), [SCRIPT, path], { timeout: 180000, windowsHide: true, maxBuffer: 2 * 1024 * 1024 }, (error, stdout, stderr) => {
      if (error) {
        resolvePromise({ error: String(stderr || error.message).slice(-800) })
        return
      }
      const lines = String(stdout || '').trim().split(/\r?\n/).filter(Boolean)
      for (let index = lines.length - 1; index >= 0; index -= 1) {
        try {
          const parsed = JSON.parse(lines[index])
          if (parsed && typeof parsed === 'object') {
            resolvePromise(parsed)
            return
          }
        } catch {}
      }
      resolvePromise({ error: 'cleanup analyzer returned no JSON' })
    })
  })
}

export function cleanupDecision(analysis) {
  if (!analysis || analysis.error) return null
  const separate = analysis.has_accompaniment !== 'none'
  const dereverb = Number(analysis.reverb_score) > 0.55
  const deechoAgg = Number(analysis.echo_score) > 0.55 ? 10 : 0
  return {
    separate,
    dereverb,
    deecho_agg: deechoAgg,
    confidence: analysis.has_accompaniment === 'unknown' ? 'low' : 'medium',
    reasons: [
      `accompaniment=${analysis.has_accompaniment}`,
      `reverb=${analysis.reverb_score}`,
      `echo=${analysis.echo_score}`,
    ],
    analysis,
  }
}
