import { mkdirSync, readFileSync, writeFileSync, readdirSync, existsSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { randomUUID } from 'node:crypto'

export function defaultWorkspace() {
  const base = process.env.LOCALAPPDATA || process.env.APPDATA || process.cwd()
  return join(base, 'VoiceSmith', 'soVITS-autopilot')
}

export function workspaceRoot(config = {}) {
  const root = config.workspace ? resolve(config.workspace) : defaultWorkspace()
  mkdirSync(join(root, 'plans'), { recursive: true })
  return root
}

export function newPlanId() {
  return `plan_${Date.now().toString(36)}_${randomUUID().slice(0, 8)}`
}

export function planPath(root, planId) {
  return join(root, 'plans', `${planId}.json`)
}

export function writePlan(root, plan) {
  const path = planPath(root, plan.plan_id)
  writeFileSync(path, JSON.stringify(plan, null, 2), 'utf8')
  return path
}

export function readPlan(root, planId) {
  const path = planPath(root, planId)
  if (!existsSync(path)) return null
  return JSON.parse(readFileSync(path, 'utf8'))
}

export function listPlans(root, limit = 20) {
  const dir = join(root, 'plans')
  if (!existsSync(dir)) return []
  return readdirSync(dir)
    .filter((name) => name.endsWith('.json'))
    .sort()
    .reverse()
    .slice(0, limit)
    .map((name) => {
      try {
        const plan = JSON.parse(readFileSync(join(dir, name), 'utf8'))
        return {
          plan_id: plan.plan_id,
          status: plan.status,
          created_at: plan.created_at,
          sources: plan.sources?.map((item) => item.path) || [],
          goal: plan.goal,
          preference: plan.preference,
        }
      } catch {
        return null
      }
    })
    .filter(Boolean)
}
