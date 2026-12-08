import { probeAudio, normalizeSource } from './lib/audio.mjs'
import { probeHardware } from './lib/hardware.mjs'
import { assetsRoot, discoverModels } from './lib/models.mjs'
import { ensureModels, modelState } from './lib/download.mjs'
import { buildPlan } from './lib/plan.mjs'
import { pickReference } from './lib/reference.mjs'
import { analyzeCleanup, cleanupDecision } from './lib/cleanup.mjs'
import { listPlans, newPlanId, readPlan, workspaceRoot, writePlan } from './lib/store.mjs'
import { cancelRun, createRun, getRun, hasRunning, listRuns } from './lib/jobs.mjs'
import { startRun } from './lib/run.mjs'
import { readFileSync, existsSync } from 'node:fs'
import { join } from 'node:path'

export const inject = ['tools']

function configOf(raw = {}) {
  return {
    workspace: raw.workspace || '',
    voiceSmithRoot: raw.voiceSmithRoot || 'D:/program/voice-smith/VoiceSmith',
    ffprobePath: raw.ffprobePath || '',
    ffmpegPath: raw.ffmpegPath || '',
    maxTrainingMinutes: Number(raw.maxTrainingMinutes) || 0,
    apiBase: raw.apiBase || '',
    apiToken: raw.apiToken || '',
    pollMs: Number(raw.pollMs) || 5000,
    alignmentPythonPath: raw.alignmentPythonPath || '',
    alignmentModelDir: raw.alignmentModelDir || '',
  }
}

async function makePlan(args, config) {
  const sources = []
  for (const raw of args.sources || []) {
    const source = normalizeSource(raw)
    sources.push(await probeAudio(source, config))
  }
  let override = null
  if (args.reference_audio_path) {
    const probed = await probeAudio(args.reference_audio_path, config)
    override = {
      path: probed.path,
      text: args.reference_text || '',
      valid: probed.status !== 'skipped' && probed.status !== 'rejected',
      reason: probed.status === 'skipped' || probed.status === 'rejected'
        ? probed.reason || 'reference audio is not usable'
        : 'user provided reference audio',
      profile: probed,
    }
  }
  const root = workspaceRoot(config)
  const hardware = await probeHardware(root)
  const models = discoverModels(config)
  const planId = newPlanId()
  const plan = buildPlan({
    sources,
    text: args.text,
    goal: args.goal || 'clone',
    preference: args.preference || 'balanced',
    referenceOverride: override,
    hardware,
    models,
    config,
  })
  plan.plan_id = planId
  if (!override) plan.reference = await pickReference(plan, config, root)
  const cleanupAnalysis = await analyzeCleanup(plan.sources.find((item) => item.status !== 'skipped' && item.status !== 'rejected'), config)
  const cleanup = cleanupDecision(cleanupAnalysis)
  if (cleanup) plan.cleanup = { ...plan.cleanup, ...cleanup }
  plan.plan_path = writePlan(root, plan)
  return plan
}

const planParameters = {
  type: 'object',
  additionalProperties: false,
  properties: {
    sources: {
      type: 'array',
      items: { type: 'string' },
      description: 'Absolute or workspace-relative paths to one or more raw audio files.',
    },
    text: { type: 'string', description: 'Text to synthesize later; used to estimate long-text segmentation.' },
    goal: { type: 'string', enum: ['clone', 'dub', 'preview'], description: 'Defaults to clone.' },
    preference: { type: 'string', enum: ['fast', 'balanced', 'best'], description: 'Defaults to balanced.' },
    reference_audio_path: { type: 'string', description: 'Optional user override for automatic reference audio.' },
    reference_text: { type: 'string', description: 'Optional transcript paired with reference_audio_path.' },
  },
  required: ['sources', 'text'],
}

const planOutput = {
  schema: {
    type: 'object',
    additionalProperties: false,
    properties: {
      ok: { type: 'boolean' },
      message: { type: 'string' },
      plan: { type: 'object', additionalProperties: true },
    },
    required: ['ok', 'message', 'plan'],
  },
  render: (_args, value) => [{ type: 'text', text: JSON.stringify(value, null, 2) }],
}

export function apply(ctx, rawConfig = {}) {
  const config = configOf(rawConfig)

  ctx.tools.register({
    name: 'sovits_autopilot_plan',
    description: 'Analyze raw audio and build a reproducible V4 SoVITS voice-cloning plan. Does not train or synthesize.',
    parameters: planParameters,
    output: planOutput,
    execute: async (args) => {
      const plan = await makePlan(args, config)
      return {
        ok: plan.status !== 'rejected',
        message: plan.status === 'ready' ? 'Plan ready.' : `Plan status: ${plan.status}.`,
        plan,
      }
    },
  })

  ctx.tools.register({
    name: 'sovits_autopilot_projects',
    description: 'List saved SoVITS Autopilot plans in the plugin workspace.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        limit: { type: 'number', description: 'Maximum plans to return; default 20.' },
      },
    },
    output: {
      schema: {
        type: 'object',
        additionalProperties: false,
        properties: {
          root: { type: 'string' },
          items: { type: 'array', items: { type: 'object', additionalProperties: true } },
        },
        required: ['root', 'items'],
      },
      render: (_args, value) => [{ type: 'text', text: JSON.stringify(value, null, 2) }],
    },
    execute: async (args) => {
      const root = workspaceRoot(config)
      return { root, items: listPlans(root, Math.max(1, Math.min(Number(args.limit) || 20, 100))) }
    },
  })

  ctx.tools.register({
    name: 'sovits_autopilot_status',
    description: 'Read one saved SoVITS Autopilot plan by id.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        plan_id: { type: 'string', description: 'Plan id returned by sovits_autopilot_plan.' },
      },
      required: ['plan_id'],
    },
    output: {
      schema: {
        type: 'object',
        additionalProperties: false,
        properties: {
          plan: { type: 'object', additionalProperties: true },
        },
        required: ['plan'],
      },
      render: (_args, value) => [{ type: 'text', text: JSON.stringify(value.plan, null, 2) }],
    },
    execute: async (args) => {
      const root = workspaceRoot(config)
      const plan = readPlan(root, args.plan_id)
      if (!plan) throw new Error(`plan not found: ${args.plan_id}`)
      return { plan }
    },
  })

  ctx.tools.register({
    name: 'sovits_autopilot_run',
    description: 'Queue and start a saved V4 SoVITS Autopilot plan. Returns immediately with a run id; poll run_status.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        plan_id: { type: 'string', description: 'Plan id returned by sovits_autopilot_plan.' },
      },
      required: ['plan_id'],
    },
    output: {
      schema: { type: 'object', additionalProperties: true },
      render: (_args, value) => [{ type: 'text', text: JSON.stringify(value, null, 2) }],
    },
    execute: async (args) => {
      const root = workspaceRoot(config)
      const plan = readPlan(root, args.plan_id)
      if (!plan) throw new Error(`plan not found: ${args.plan_id}`)
      const active = hasRunning(root)
      const job = createRun(root, plan)
      if (!active) startRun({ root, job, plan, config })
      return { ok: true, run_id: job.run_id, status: active ? 'queued' : 'running' }
    },
  })

  ctx.tools.register({
    name: 'sovits_autopilot_run_status',
    description: 'Read the status of a SoVITS Autopilot run.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        run_id: { type: 'string', description: 'Run id returned by sovits_autopilot_run.' },
      },
      required: ['run_id'],
    },
    output: {
      schema: { type: 'object', additionalProperties: true },
      render: (_args, value) => [{ type: 'text', text: JSON.stringify(value, null, 2) }],
    },
    execute: async (args) => {
      const root = workspaceRoot(config)
      const job = getRun(root, args.run_id)
      if (!job) throw new Error(`run not found: ${args.run_id}`)
      return { job }
    },
  })

  ctx.tools.register({
    name: 'sovits_autopilot_report',
    description: 'Read the report of a finished SoVITS Autopilot run.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        run_id: { type: 'string', description: 'Run id returned by sovits_autopilot_run.' },
      },
      required: ['run_id'],
    },
    output: {
      schema: { type: 'object', additionalProperties: true },
      render: (_args, value) => [{ type: 'text', text: JSON.stringify(value, null, 2) }],
    },
    execute: async (args) => {
      const root = workspaceRoot(config)
      const path = join(root, 'runs', `${args.run_id}.report.json`)
      if (!existsSync(path)) throw new Error(`report not found for run: ${args.run_id}`)
      return { report: JSON.parse(readFileSync(path, 'utf8')) }
    },
  })

  ctx.tools.register({
    name: 'sovits_autopilot_cancel',
    description: 'Request cancellation of a SoVITS Autopilot run at the next safe stage boundary. Running preprocess cannot be interrupted.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        run_id: { type: 'string', description: 'Run id returned by sovits_autopilot_run.' },
      },
      required: ['run_id'],
    },
    output: {
      schema: { type: 'object', additionalProperties: true },
      render: (_args, value) => [{ type: 'text', text: JSON.stringify(value, null, 2) }],
    },
    execute: async (args) => {
      const root = workspaceRoot(config)
      const job = cancelRun(root, args.run_id)
      if (!job) throw new Error(`run not found: ${args.run_id}`)
      return { ok: true, job }
    },
  })

  ctx.tools.register({
    name: 'sovits_autopilot_batch',
    description: 'Submit at most one SoVITS Autopilot plan as a batch task. Multiple tasks must use repeated calls and the queue.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        plan_id: { type: 'string', description: 'Plan id returned by sovits_autopilot_plan.' },
      },
      required: ['plan_id'],
    },
    output: {
      schema: { type: 'object', additionalProperties: true },
      render: (_args, value) => [{ type: 'text', text: JSON.stringify(value, null, 2) }],
    },
    execute: async (args) => {
      const root = workspaceRoot(config)
      const plan = readPlan(root, args.plan_id)
      if (!plan) throw new Error(`plan not found: ${args.plan_id}`)
      const active = hasRunning(root)
      const job = createRun(root, plan)
      if (!active) startRun({ root, job, plan, config })
      return { ok: true, run_id: job.run_id, status: active ? 'queued' : 'running', max_batch_size: 1 }
    },
  })

  ctx.tools.register({
    name: 'sovits_autopilot_models',
    description: 'Check or download the required V4 base assets (s1v3, s2Gv4, vocoder). Downloads are sha256-verified and fall back across mirrors.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        action: { type: 'string', enum: ['status', 'ensure'], description: 'status checks only; ensure downloads missing files.' },
        allow_download: { type: 'boolean', description: 'Set false to report missing assets without network access.' },
      },
    },
    output: {
      schema: { type: 'object', additionalProperties: true },
      render: (_args, value) => [{ type: 'text', text: JSON.stringify(value, null, 2) }],
    },
    timeoutMs: 3600_000,
    execute: async (args) => {
      const root = assetsRoot(config)
      if (args.action !== 'ensure') return { assets_root: root, items: modelState(root) }
      return ensureModels(root, { allowDownload: args.allow_download !== false })
    },
  })

  ctx.tools.register({
    name: 'sovits_autopilot_queue',
    description: 'Show queued and running SoVITS Autopilot tasks with the AI-computed priority score and reason.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {},
    },
    output: {
      schema: { type: 'object', additionalProperties: true },
      render: (_args, value) => [{ type: 'text', text: JSON.stringify(value, null, 2) }],
    },
    execute: async () => {
      const root = workspaceRoot(config)
      const items = listRuns(root)
        .filter((job) => ['queued', 'running', 'stopping'].includes(job.status))
        .sort((a, b) => (b.priority_score || 0) - (a.priority_score || 0))
      return { items }
    },
  })
}
