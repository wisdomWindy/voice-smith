import { existsSync, readdirSync, statSync } from 'node:fs'
import { join, resolve } from 'node:path'

export function voiceSmithRoot(config = {}) {
  return config.voiceSmithRoot ? resolve(config.voiceSmithRoot) : 'D:/program/voice-smith/VoiceSmith'
}

export function assetsRoot(config = {}) {
  return join(voiceSmithRoot(config), 'data', 'assets', 'gpt-sovits', 'GPT_SoVITS', 'pretrained_models')
}

export function modelsRoot(config = {}) {
  return join(voiceSmithRoot(config), 'models')
}

function isFile(path) {
  try {
    return statSync(path).isFile()
  } catch {
    return false
  }
}

function newest(dir, matcher) {
  if (!existsSync(dir)) return null
  const files = readdirSync(dir)
    .filter((name) => matcher.test(name))
    .map((name) => join(dir, name))
    .filter(isFile)
    .sort()
  return files.at(-1) || null
}

export function discoverModels(config = {}) {
  const assets = assetsRoot(config)
  const base = {
    gpt: join(assets, 's1v3.ckpt'),
    sovits: join(assets, 'gsv-v4-pretrained', 's2Gv4.pth'),
    vocoder: join(assets, 'gsv-v4-pretrained', 'vocoder.pth'),
  }
  const assetsReady = Object.values(base).every(isFile)
  const root = modelsRoot(config)
  const experiments = []
  if (existsSync(root)) {
    for (const name of readdirSync(root)) {
      const dir = join(root, name)
      try {
        if (!statSync(dir).isDirectory()) continue
      } catch {
        continue
      }
      const gpt = newest(join(dir, 'logs_s1'), /\.ckpt$/i)
      const sovits = newest(join(dir, 'logs_s2_v4'), /_e\d+_s\d+(?:_l\d+)?\.pth$/i) || newest(join(dir, 'logs_s2_v4'), /^G_.*\.pth$/i)
      experiments.push({
        name,
        dir,
        complete: Boolean(gpt && sovits),
        gpt_model: gpt,
        sovits_model: sovits,
      })
    }
  }
  return {
    assets_root: assets,
    models_root: root,
    assets_ready: assetsReady,
    base: {
      gpt: { path: base.gpt, present: isFile(base.gpt) },
      sovits: { path: base.sovits, present: isFile(base.sovits) },
      vocoder: { path: base.vocoder, present: isFile(base.vocoder) },
    },
    experiments,
    complete_models: experiments.filter((item) => item.complete),
  }
}

export function pickModelCandidates(models, profile) {
  const complete = models.complete_models || []
  return complete
    .map((item) => ({
      name: item.name,
      gpt_model: item.gpt_model,
      sovits_model: item.sovits_model,
      reason: 'complete SoVITS + GPT model under the V4 layout',
    }))
    .sort((a, b) => String(b.name).localeCompare(String(a.name)))
    .slice(0, 5)
}
