import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const RUNS = new Map()

function runsDir(root) {
  const dir = join(root, 'runs')
  mkdirSync(dir, { recursive: true })
  return dir
}

function save(root, job) {
  writeFileSync(join(runsDir(root), `${job.run_id}.json`), JSON.stringify(job, null, 2), 'utf8')
}

export function hasRunning(root) {
  return listRuns(root).some((job) => job.status === 'running')
}

function priority(plan) {
  const goal = plan?.goal || 'clone'
  const base = goal === 'preview' ? 80 : goal === 'dub' ? 50 : 60
  const textPenalty = Math.min(20, Math.floor((plan?.text?.length || 0) / 500))
  return { score: Math.max(1, base - textPenalty), reason: 'goal=' + goal + '; text=' + (plan?.text?.length || 0) + '; base=' + base }
}

export function createRun(root, plan) {
  const job = {
    run_id: `run_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`,
    plan_id: plan.plan_id,
    status: 'queued',
    stage: 'queued',
    progress: 0,
    started_at: null,
    updated_at: new Date().toISOString(),
    cancelled: false,
    error: null,
    training_id: null,
    voice_id: null,
    synthesis_id: null,
    audio_path: null,
    plan_path: plan.plan_path || null,
    priority_score: priority(plan).score,
    priority_reason: priority(plan).reason,
  }
  RUNS.set(job.run_id, job)
  save(root, job)
  return job
}

export function getRun(root, runId) {
  if (RUNS.has(runId)) return RUNS.get(runId)
  const path = join(runsDir(root), `${runId}.json`)
  if (!existsSync(path)) return null
  const job = JSON.parse(readFileSync(path, 'utf8'))
  RUNS.set(runId, job)
  return job
}

export function updateRun(root, runId, patch) {
  const job = getRun(root, runId)
  if (!job) return null
  const merged = { ...job, ...patch, updated_at: new Date().toISOString() }
  const clean = JSON.parse(JSON.stringify(merged))
  Object.assign(job, clean)
  save(root, job)
  return job
}

export function setStage(root, runId, stage, progress) {
  return updateRun(root, runId, { stage, progress })
}

export function finishRun(root, runId, status, patch = {}) {
  return updateRun(root, runId, { status, ...(status === 'succeeded' ? { progress: 100 } : {}), ...patch })
}

export function cancelRun(root, runId) {
  const job = getRun(root, runId)
  if (!job) return null
  if (['succeeded', 'failed', 'cancelled'].includes(job.status)) return job
  return updateRun(root, runId, { cancelled: true, status: 'stopping', stage: 'cancelling' })
}

export function isCancelled(root, runId) {
  return Boolean(getRun(root, runId)?.cancelled)
}

export function listRuns(root) {
  const dir = runsDir(root)
  return readdirSync(dir)
    .filter((name) => name.endsWith('.json'))
    .map((name) => {
      try {
        return JSON.parse(readFileSync(join(dir, name), 'utf8'))
      } catch {
        return null
      }
    })
    .filter(Boolean)
    .sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)))
}
