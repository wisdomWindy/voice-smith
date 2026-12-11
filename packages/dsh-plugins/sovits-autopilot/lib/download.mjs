import { createHash } from 'node:crypto'
import { createWriteStream, existsSync, mkdirSync, renameSync, rmSync, statSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { Readable } from 'node:stream'
import { pipeline } from 'node:stream/promises'

export const REQUIRED = [
  {
    id: 'gpt',
    file: 's1v3.ckpt',
    sha256: null,
    urls: [
      'https://hf-mirror.com/lj1995/GPT-SoVITS/resolve/main/s1v3.ckpt',
      'https://huggingface.co/lj1995/GPT-SoVITS/resolve/main/s1v3.ckpt',
    ],
  },
  {
    id: 'sovits',
    file: 'gsv-v4-pretrained/s2Gv4.pth',
    sha256: '906fe22f48c3e037a389df291d4d32a9414e15dbb8f9628643e83aaced109ea4',
    urls: [
      'https://hf-mirror.com/lj1995/GPT-SoVITS/resolve/main/gsv-v4-pretrained/s2Gv4.pth',
      'https://huggingface.co/lj1995/GPT-SoVITS/resolve/main/gsv-v4-pretrained/s2Gv4.pth',
    ],
  },
  {
    id: 'vocoder',
    file: 'gsv-v4-pretrained/vocoder.pth',
    sha256: '4d611913df7b12d49e8976c944558d2d096816365edfc6c35a9e85b67dd14ed9',
    urls: [
      'https://hf-mirror.com/lj1995/GPT-SoVITS/resolve/main/gsv-v4-pretrained/vocoder.pth',
      'https://huggingface.co/lj1995/GPT-SoVITS/resolve/main/gsv-v4-pretrained/vocoder.pth',
    ],
  },
]

export function modelState(assetsRoot) {
  return REQUIRED.map((item) => {
    const path = join(assetsRoot, item.file)
    return {
      id: item.id,
      path,
      present: existsSync(path),
      bytes: existsSync(path) ? statSync(path).size : 0,
      verified: null,
    }
  })
}

async function sha256File(path) {
  const hash = createHash('sha256')
  const stream = (await import('node:fs')).createReadStream(path)
  for await (const chunk of stream) hash.update(chunk)
  return hash.digest('hex')
}

async function downloadOne(item, assetsRoot, log) {
  const target = join(assetsRoot, item.file)
  mkdirSync(dirname(target), { recursive: true })
  const errors = []
  for (const url of item.urls) {
    try {
      log?.(`trying ${url}`)
      const response = await fetch(url, { redirect: 'follow' })
      if (!response.ok || !response.body) throw new Error(`HTTP ${response.status}`)
      const temp = `${target}.part`
      await pipeline(Readable.fromWeb(response.body), createWriteStream(temp))
      if (item.sha256) {
        const actual = await sha256File(temp)
        if (actual !== item.sha256) {
          rmSync(temp, { force: true })
          throw new Error(`sha256 mismatch: got ${actual}`)
        }
      }
      renameSync(temp, target)
      return { ok: true, id: item.id, path: target, url, sha256_verified: Boolean(item.sha256) }
    } catch (error) {
      errors.push(`${url}: ${error?.message || error}`)
    }
  }
  return { ok: false, id: item.id, path: target, errors }
}

export async function ensureModels(assetsRoot, { allowDownload = true, log, items = REQUIRED } = {}) {
  const before = items.map((item) => {
    const path = join(assetsRoot, item.file)
    return { id: item.id, path, present: existsSync(path), bytes: existsSync(path) ? statSync(path).size : 0, verified: null }
  })
  const results = []
  for (const [index, item] of items.entries()) {
    const state = before[index]
    if (state.present) {
      results.push({ ...state, ok: true, skipped: true })
      continue
    }
    if (!allowDownload) {
      results.push({ ...state, ok: false, errors: ['download disabled'] })
      continue
    }
    results.push(await downloadOne(item, assetsRoot, log))
  }
  return { assets_root: assetsRoot, items: results }
}
