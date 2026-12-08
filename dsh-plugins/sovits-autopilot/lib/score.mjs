import { execFile } from 'node:child_process'
import { existsSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
const SCRIPTS = resolve(HERE, '..', 'scripts')

function python(config) {
  if (config?.pythonPath) return config.pythonPath
  const root = config?.voiceSmithRoot || 'D:/program/voice-smith/VoiceSmith'
  return resolve(root, 'runtime', 'python.exe')
}

export function scoreSpeaker(candidate, reference, config = {}) {
  if (!candidate || !reference || !existsSync(candidate) || !existsSync(reference)) {
    return Promise.resolve({ speaker_similarity: null, error: 'candidate or reference audio missing' })
  }
  const root = config.voiceSmithRoot || 'D:/program/voice-smith/VoiceSmith'
  const assets = resolve(root, 'data', 'assets', 'gpt-sovits', 'GPT_SoVITS', 'pretrained_models')
  const engine = resolve(root, 'upstream', 'GPT-SoVITS', 'GPT_SoVITS')
  const script = resolve(SCRIPTS, 'score_speaker.py')
  return new Promise((resolvePromise) => {
    execFile(python(config), [script, JSON.stringify({ candidate, reference, assets, engine })], {
      timeout: 180000,
      windowsHide: true,
      maxBuffer: 4 * 1024 * 1024,
    }, (error, stdout, stderr) => {
      if (error) {
        resolvePromise({ speaker_similarity: null, error: String(stderr || error.message).slice(-800) })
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
      resolvePromise({ speaker_similarity: null, error: 'scorer returned no JSON' })
    })
  })
}

export function scoreQuality(candidate, config = {}) {
  if (!candidate || !existsSync(candidate)) {
    return Promise.resolve({ naturalness: null, error: 'candidate audio missing' })
  }
  const script = resolve(SCRIPTS, 'score_quality.py')
  return new Promise((resolvePromise) => {
    execFile(python(config), [script, candidate], {
      timeout: 300000,
      windowsHide: true,
      maxBuffer: 4 * 1024 * 1024,
    }, (error, stdout, stderr) => {
      if (error) {
        resolvePromise({ naturalness: null, error: String(stderr || error.message).slice(-800) })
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
      resolvePromise({ naturalness: null, error: 'quality scorer returned no JSON' })
    })
  })
}

export function scoreProsody(candidate, reference, config = {}) {
  if (!candidate || !existsSync(candidate)) {
    return Promise.resolve({ score: null, error: 'candidate audio missing' })
  }
  const script = resolve(SCRIPTS, 'score_prosody.py')
  return new Promise((resolvePromise) => {
    execFile(python(config), [script, JSON.stringify({ candidate, reference: reference || null })], {
      timeout: 300000,
      windowsHide: true,
      maxBuffer: 8 * 1024 * 1024,
    }, (error, stdout, stderr) => {
      if (error) {
        resolvePromise({ score: null, error: String(stderr || error.message).slice(-800) })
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
      resolvePromise({ score: null, error: 'prosody scorer returned no JSON' })
    })
  })
}

function alignmentPython(config) {
  if (config?.alignmentPythonPath) return config.alignmentPythonPath
  const root = config?.voiceSmithRoot || 'D:/program/voice-smith/VoiceSmith'
  const cwdVenv = resolve(process.cwd(), 'sidecar', '.venv', 'Scripts', 'python.exe')
  const rootVenv = resolve(root, '..', 'sidecar', '.venv', 'Scripts', 'python.exe')
  if (existsSync(cwdVenv)) return cwdVenv
  return existsSync(rootVenv) ? rootVenv : python(config)
}

export function scoreWordStress(candidate, text, config = {}) {
  if (!candidate || !existsSync(candidate)) {
    return Promise.resolve({ words: [], error: 'candidate audio missing' })
  }
  const modelDir = config.alignmentModelDir
    || resolve(config.voiceSmithRoot || 'D:/program/voice-smith/VoiceSmith', 'data', 'assets', 'wav2vec2-zh')
  const script = resolve(SCRIPTS, 'word_stress.py')
  return new Promise((resolvePromise) => {
    execFile(alignmentPython(config), [script, JSON.stringify({ audio: candidate, text, model_dir: modelDir })], {
      timeout: 600000,
      windowsHide: true,
      maxBuffer: 16 * 1024 * 1024,
    }, (error, stdout, stderr) => {
      if (error) {
        resolvePromise({ words: [], error: String(stderr || error.message).slice(-1200), model_dir: modelDir })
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
      resolvePromise({ words: [], error: 'word stress scorer returned no JSON', model_dir: modelDir })
    })
  })
}
