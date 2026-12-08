import { execFile } from 'node:child_process'
import { existsSync, statSync } from 'node:fs'
import { basename, isAbsolute, resolve } from 'node:path'

function run(file, args, timeout = 20000) {
  return new Promise((resolvePromise) => {
    execFile(file, args, { timeout, windowsHide: true, maxBuffer: 8 * 1024 * 1024 }, (error, stdout, stderr) => {
      resolvePromise({ error, stdout: String(stdout || ''), stderr: String(stderr || '') })
    })
  })
}

function candidate(tool, config) {
  if (config?.[`${tool}Path`]) return config[`${tool}Path`]
  const root = config?.voiceSmithRoot
  if (root) {
    const bundled = resolve(root, 'data', 'assets', 'bin', `${tool}.exe`)
    if (existsSync(bundled)) return bundled
  }
  return tool
}

export function normalizeSource(path) {
  return isAbsolute(path) ? resolve(path) : resolve(process.cwd(), path)
}

function parseRate(value) {
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

function parseSilence(stderr) {
  let total = 0
  for (const match of stderr.matchAll(/silence_duration:\s*([0-9.]+)/g)) {
    total += Number(match[1]) || 0
  }
  return total
}

function parseVolume(stderr) {
  const mean = stderr.match(/mean_volume:\s*([-0-9.]+)\s*dB/)
  const max = stderr.match(/max_volume:\s*([-0-9.]+)\s*dB/)
  return {
    mean_db: mean ? Number(mean[1]) : null,
    peak_db: max ? Number(max[1]) : null,
  }
}

export async function probeAudio(path, config = {}) {
  const file = normalizeSource(path)
  if (!existsSync(file) || !statSync(file).isFile()) {
    return { path: file, status: 'skipped', reason: 'file not found' }
  }
  const ffprobe = candidate('ffprobe', config)
  const ffmpeg = candidate('ffmpeg', config)
  const probe = await run(ffprobe, [
    '-v', 'error',
    '-show_entries', 'format=duration,size,format_name:stream=codec_type,codec_name,sample_rate,channels',
    '-of', 'json',
    file,
  ])
  if (probe.error) {
    return { path: file, status: 'skipped', reason: `ffprobe failed: ${probe.stderr.trim() || probe.error.message}` }
  }
  let payload
  try {
    payload = JSON.parse(probe.stdout)
  } catch {
    return { path: file, status: 'skipped', reason: 'ffprobe returned invalid JSON' }
  }
  const audio = (payload.streams || []).find((stream) => stream.codec_type === 'audio') || {}
  const duration = Number(payload.format?.duration)
  if (!Number.isFinite(duration) || duration <= 0) {
    return { path: file, status: 'skipped', reason: 'no audio duration' }
  }

  const silenceRun = await run(ffmpeg, ['-hide_banner', '-i', file, '-af', 'silencedetect=noise=-35dB:d=0.35', '-f', 'null', '-'], 30000)
  const volumeRun = await run(ffmpeg, ['-hide_banner', '-i', file, '-af', 'volumedetect', '-f', 'null', '-'], 30000)
  const silenceSec = silenceRun.error ? null : parseSilence(silenceRun.stderr)
  const volume = volumeRun.error ? { mean_db: null, peak_db: null } : parseVolume(volumeRun.stderr)
  const silenceRatio = silenceSec === null ? null : Math.min(1, silenceSec / duration)

  let status = 'usable'
  const reasons = []
  if (duration < 1) {
    status = 'rejected'
    reasons.push('duration under 1s')
  } else if (duration < 30) {
    status = 'rejected'
    reasons.push('duration under 30s; preview only')
  } else if (silenceRatio !== null && silenceRatio > 0.6) {
    status = 'rejected'
    reasons.push('mostly silence')
  } else if (silenceRatio !== null && silenceRatio > 0.35) {
    status = 'needs_cleanup'
    reasons.push('long silence; trim before training')
  }
  if (volume.peak_db !== null && volume.peak_db > -0.1) {
    status = status === 'rejected' ? status : 'needs_cleanup'
    reasons.push('possible clipping near 0 dBFS')
  }

  return {
    path: file,
    file: basename(file),
    status,
    reasons,
    duration_sec: Number(duration.toFixed(3)),
    sample_rate: parseRate(audio.sample_rate),
    channels: parseRate(audio.channels),
    codec: audio.codec_name || null,
    format: payload.format?.format_name || null,
    size_bytes: Number(payload.format?.size) || null,
    silence_ratio: silenceRatio === null ? null : Number(silenceRatio.toFixed(3)),
    mean_db: volume.mean_db,
    peak_db: volume.peak_db,
    has_accompaniment: 'unknown',
    reverb_score: 'unknown',
    echo_score: 'unknown',
    language: 'unknown',
  }
}
