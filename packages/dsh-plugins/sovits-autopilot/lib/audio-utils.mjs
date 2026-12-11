import { execFile } from 'node:child_process'
import { mkdirSync, writeFileSync, existsSync } from 'node:fs'
import { dirname, resolve } from 'node:path'

function run(file, args, timeout = 60000) {
  return new Promise((resolve) => {
    execFile(file, args, { timeout, windowsHide: true, maxBuffer: 8 * 1024 * 1024 }, (error, stdout, stderr) => {
      resolve({ error, stdout: String(stdout || ''), stderr: String(stderr || '') })
    })
  })
}

function tool(config, name) {
  if (config?.[`${name}Path`]) return config[`${name}Path`]
  const root = config?.voiceSmithRoot || 'D:/program/voice-smith/VoiceSmith'
  const bundled = resolve(root, 'data', 'assets', 'bin', `${name}.exe`)
  return existsSync(bundled) ? bundled : name
}

export async function measureAudio(path, config = {}) {
  const probe = await run(tool(config, 'ffprobe'), [
    '-v', 'error', '-show_entries', 'format=duration:stream=channels,sample_rate',
    '-of', 'json', path,
  ])
  let duration = null
  let channels = null
  let sampleRate = null
  if (!probe.error) {
    try {
      const parsed = JSON.parse(probe.stdout)
      duration = Number(parsed.format?.duration) || null
      const audio = (parsed.streams || []).find((item) => item.codec_type === 'audio') || parsed.streams?.[0] || {}
      channels = Number(audio.channels) || null
      sampleRate = Number(audio.sample_rate) || null
    } catch {}
  }
  const silence = await run(tool(config, 'ffmpeg'), ['-hide_banner', '-i', path, '-af', 'silencedetect=noise=-35dB:d=0.35', '-f', 'null', '-'], 30000)
  let silenceSeconds = null
  if (!silence.error) {
    silenceSeconds = 0
    for (const match of silence.stderr.matchAll(/silence_duration:\s*([0-9.]+)/g)) silenceSeconds += Number(match[1]) || 0
  }
  const volume = await run(tool(config, 'ffmpeg'), ['-hide_banner', '-i', path, '-af', 'volumedetect', '-f', 'null', '-'], 30000)
  let peak = null
  if (!volume.error) {
    const match = volume.stderr.match(/max_volume:\s*([-0-9.]+)\s*dB/)
    peak = match ? Number(match[1]) : null
  }
  return {
    path,
    duration_sec: duration === null ? null : Number(duration.toFixed(3)),
    channels,
    sample_rate: sampleRate,
    silence_ratio: duration && silenceSeconds !== null ? Number((silenceSeconds / duration).toFixed(3)) : null,
    peak_db: peak,
    clipped: peak !== null ? peak > -0.1 : null,
  }
}

export async function concatAudio(paths, outPath, config = {}) {
  if (paths.length === 0) throw new Error('no audio chunks to concatenate')
  if (paths.length === 1) return paths[0]
  mkdirSync(dirname(outPath), { recursive: true })
  const list = `${outPath}.txt`
  writeFileSync(list, paths.map((path) => `file '${path.replace(/'/g, "'\\''")}'`).join('\n'), 'utf8')
  const result = await run(tool(config, 'ffmpeg'), ['-y', '-hide_banner', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', list, '-c', 'copy', outPath], 120000)
  if (result.error) throw new Error(`ffmpeg concat failed: ${result.stderr.slice(-500)}`)
  if (!existsSync(outPath)) throw new Error('ffmpeg concat produced no output')
  return outPath
}
