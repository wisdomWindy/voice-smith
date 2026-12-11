import test from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { probeAudio } from '../lib/audio.mjs'
import { buildPlan } from '../lib/plan.mjs'
import { recommendRank } from '../lib/hardware.mjs'
import { splitText } from '../lib/text.mjs'
import { createRun } from '../lib/jobs.mjs'
import { cleanupDecision } from '../lib/cleanup.mjs'

const fixture = join(process.cwd(), '.cache', 'sovits-plan-fixture.wav')

test('missing audio is skipped, not thrown', async () => {
  const result = await probeAudio(join(tmpdir(), 'does-not-exist.wav'), {})
  assert.equal(result.status, 'skipped')
  assert.match(result.reason, /not found/)
})

test('probe returns real duration and channels for the generated fixture', async () => {
  const result = await probeAudio(fixture, {
    ffprobePath: 'D:/program/voice-smith/VoiceSmith/data/assets/bin/ffprobe.exe',
    ffmpegPath: 'D:/program/voice-smith/VoiceSmith/data/assets/bin/ffmpeg.exe',
  })
  assert.equal(result.status, 'usable')
  assert.ok(result.duration_sec >= 39)
  assert.equal(result.channels, 1)
  assert.equal(result.sample_rate, 16000)
})

test('unsupported hardware produces a blocked training plan, not a fake rank', () => {
  const plan = buildPlan({
    sources: [{ status: 'usable', duration_sec: 120, silence_ratio: 0.1, reasons: [] }],
    text: '测试',
    goal: 'clone',
    preference: 'balanced',
    referenceOverride: null,
    hardware: { training_feasibility: 'unsupported', vram_free_mb: 0, reasons: ['no NVIDIA GPU detected'] },
    models: { assets_ready: true, base: {}, complete_models: [] },
    config: {},
  })
  assert.equal(plan.status, 'unsupported')
  assert.equal(plan.training.supported, false)
  assert.equal(plan.training.rank, null)
  assert.match(plan.training.action, /notify user/)
})

test('rank is bounded by free VRAM', () => {
  assert.equal(recommendRank({ duration_sec: 1200 }, { training_feasibility: 'limited', vram_free_mb: 6000 }), 16)
  assert.equal(recommendRank({ duration_sec: 1200 }, { training_feasibility: 'supported', vram_free_mb: 24000 }), 64)
})

test('long text is split into bounded chunks at sentence boundaries', () => {
  const text = '这是第一句。'.repeat(1200)
  const chunks = splitText(text, 6000)
  assert.ok(chunks.length >= 2)
  assert.ok(chunks.every((chunk) => chunk.length <= 6000))
  assert.equal(chunks.join(''), text)
})

test('queue priority favors preview over long dub and stores a reason', () => {
  const root = mkdtempSync(join(tmpdir(), 'sovits-q-'))
  try {
    const preview = createRun(root, { plan_id: 'p1', goal: 'preview', text: '短文本', status: 'ready' })
    const dub = createRun(root, { plan_id: 'p2', goal: 'dub', text: '长'.repeat(4000), status: 'ready' })
    assert.ok(preview.priority_score > dub.priority_score)
    assert.match(preview.priority_reason, /goal=preview/)
  } finally { rmSync(root, { recursive: true, force: true }) }
})

test('cleanup decision skips separation for a clean stereo source', () => {
  const decision = cleanupDecision({ has_accompaniment: 'none', reverb_score: 0.1, echo_score: 0.1 })
  assert.equal(decision.separate, false)
  assert.equal(decision.dereverb, false)
  assert.equal(decision.deecho_agg, 0)
})
