import { execFile } from 'node:child_process'
import { statfsSync } from 'node:fs'
import os from 'node:os'

function nvidia() {
  return new Promise((resolvePromise) => {
    execFile('nvidia-smi', ['--query-gpu=name,memory.total,memory.free', '--format=csv,noheader,nounits'], { timeout: 8000, windowsHide: true }, (error, stdout) => {
      if (error) return resolvePromise([])
      const gpus = String(stdout || '').trim().split(/\r?\n/).filter(Boolean).map((line) => {
        const [name, total, free] = line.split(',').map((item) => item.trim())
        return { name, memory_total_mb: Number(total) || null, memory_free_mb: Number(free) || null }
      })
      resolvePromise(gpus)
    })
  })
}

export async function probeHardware(workspace) {
  const gpus = await nvidia()
  const memoryTotal = os.totalmem()
  const memoryFree = os.freemem()
  let diskFree = null
  try {
    const stats = statfsSync(workspace)
    diskFree = stats.bavail * stats.bsize
  } catch {
    diskFree = null
  }
  const freeVram = gpus.reduce((max, gpu) => Math.max(max, gpu.memory_free_mb || 0), 0)
  const totalVram = gpus.reduce((max, gpu) => Math.max(max, gpu.memory_total_mb || 0), 0)
  let feasibility = 'unknown'
  const reasons = []
  if (gpus.length === 0) {
    feasibility = 'unsupported'
    reasons.push('no NVIDIA GPU detected')
  } else if (freeVram < 4096) {
    feasibility = 'unsupported'
    reasons.push(`free VRAM ${freeVram} MB is below the minimum viable training window`)
  } else if (freeVram < 8192) {
    feasibility = 'limited'
    reasons.push(`free VRAM ${freeVram} MB; use low rank and small batch`)
  } else {
    feasibility = 'supported'
  }
  if (diskFree !== null && diskFree < 8 * 1024 ** 3) {
    feasibility = feasibility === 'unsupported' ? feasibility : 'limited'
    reasons.push('free disk below 8 GB')
  }
  return {
    gpus,
    vram_free_mb: gpus.length ? freeVram : 0,
    vram_total_mb: gpus.length ? totalVram : 0,
    memory_total_gb: Number((memoryTotal / 1024 ** 3).toFixed(1)),
    memory_free_gb: Number((memoryFree / 1024 ** 3).toFixed(1)),
    disk_free_gb: diskFree === null ? null : Number((diskFree / 1024 ** 3).toFixed(1)),
    training_feasibility: feasibility,
    reasons,
  }
}

export function recommendRank(profile, hardware) {
  const duration = profile?.duration_sec || 0
  let rank = 32
  if (duration < 60) rank = 8
  else if (duration < 300) rank = 16
  else if (duration < 900) rank = 32
  else if (duration < 1800) rank = 64
  else rank = 128
  const vram = hardware?.vram_free_mb || 0
  if (hardware?.training_feasibility === 'unsupported') return null
  if (vram > 0 && vram < 6144) rank = Math.min(rank, 16)
  else if (vram > 0 && vram < 10240) rank = Math.min(rank, 32)
  else if (vram > 0 && vram < 16384) rank = Math.min(rank, 64)
  return rank
}
