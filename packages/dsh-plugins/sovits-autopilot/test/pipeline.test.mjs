import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { createRun, getRun } from '../lib/jobs.mjs'
import { executeRun } from '../lib/run.mjs'

function listen(server) {
  return new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server.address().port)))
}

function json(response, status, body) {
  response.writeHead(status, { 'content-type': 'application/json' })
  response.end(JSON.stringify(body))
}

test('pipeline calls preprocess, training, publish, synthesis in order and passes lora_rank', async () => {
  const calls = []
  let trainingPolls = 0
  let synthesisPolls = 0
  const server = createServer((request, response) => {
    let body = ''
    request.on('data', (chunk) => { body += chunk })
    request.on('end', () => {
      calls.push(`${request.method} ${request.url}`)
      if (request.url === '/health') return json(response, 200, { assets_ready: true, mock: false })
      if (request.url === '/api/v1/tasks' && request.method === 'POST') {
        assert.equal(JSON.parse(body).payload.audio_paths.length, 1)
        return json(response, 202, { id: 'task_1' })
      }
      if (request.url === '/api/v1/tasks/task_1') {
        return json(response, 200, { status: 'succeeded', result: { list_path: 'D:/tmp/list.list', count: 1 } })
      }
      if (request.url === '/api/v1/trainings' && request.method === 'POST') {
        const payload = JSON.parse(body)
        assert.equal(payload.lora_rank, 16)
        assert.equal(payload.s2_epochs, 4)
        return json(response, 202, { id: 'tr_1' })
      }
      if (request.url === '/api/v1/trainings/tr_1') {
        trainingPolls += 1
        return json(response, 200, trainingPolls < 2
          ? { status: 'running', detail: 'training' }
          : { status: 'succeeded', s1_model: 'gpt.ckpt', s2_model: 'sovits.pth' })
      }
      if (request.url === '/api/v1/trainings/tr_1/publish') return json(response, 200, { voice_id: 'voice_1' })
      if (request.url === '/api/v1/syntheses' && request.method === 'POST') {
        const payload = JSON.parse(body)
        assert.equal(payload.voice_id, 'voice_1')
        assert.ok(payload.text.length > 0)
        return json(response, 202, { job_id: 'syn_1' })
      }
      if (request.url === '/api/v1/syntheses/syn_1') {
        synthesisPolls += 1
        return json(response, 200, synthesisPolls < 2
          ? { status: 'running' }
          : { status: 'succeeded', audio_path: 'D:/tmp/out.wav' })
      }
      return json(response, 404, { detail: 'not found' })
    })
  })
  const port = await listen(server)
  const root = mkdtempSync(join(tmpdir(), 'sovits-run-'))
  try {
    const plan = {
      plan_id: 'plan_test',
      status: 'ready',
      text: '你好，这是测试。',
      sources: [{ path: 'D:/tmp/in.wav', status: 'usable', duration_sec: 120 }],
      training: { rank: 16, s2_epochs: 4, gpt_epochs: 15, supported: true },
    }
    const job = createRun(root, plan)
    const config = { apiBase: `http://127.0.0.1:${port}`, apiToken: 'test', pollMs: 5 }
    await executeRun({ root, job, plan, config })
    const finished = getRun(root, job.run_id)
    assert.equal(finished.status, 'succeeded', JSON.stringify(finished))
    assert.equal(finished.audio_path, 'D:/tmp/out.wav')
    assert.deepEqual(calls.slice(0, 5), [
      'GET /health',
      'POST /api/v1/tasks',
      'GET /api/v1/tasks/task_1',
      'POST /api/v1/trainings',
      'GET /api/v1/trainings/tr_1',
    ])
    const report = JSON.parse(readFileSync(join(root, 'runs', `${job.run_id}.report.json`), 'utf8'))
    assert.equal(report.voice_id, 'voice_1')
    assert.equal(report.synthesis.audio_path, 'D:/tmp/out.wav')
  } finally {
    server.close()
    rmSync(root, { recursive: true, force: true })
  }
})

test('training failure is reported without synthesis', async () => {
  const calls = []
  const server = createServer((request, response) => {
    calls.push(`${request.method} ${request.url}`)
    if (request.url === '/health') return json(response, 200, { assets_ready: true, mock: false })
    if (request.url === '/api/v1/tasks' && request.method === 'POST') return json(response, 202, { id: 'task_2' })
    if (request.url === '/api/v1/tasks/task_2') return json(response, 200, { status: 'succeeded', result: { list_path: 'D:/tmp/list.list', count: 1 } })
    if (request.url === '/api/v1/trainings' && request.method === 'POST') return json(response, 202, { id: 'tr_2' })
    if (request.url === '/api/v1/trainings/tr_2') return json(response, 200, { status: 'failed', detail: 'OOM' })
    return json(response, 404, { detail: 'not found' })
  })
  const port = await listen(server)
  const root = mkdtempSync(join(tmpdir(), 'sovits-run-'))
  try {
    const plan = { plan_id: 'plan_fail', status: 'ready', text: 'x', sources: [{ path: 'D:/tmp/in.wav', status: 'usable' }], training: { rank: 8, s2_epochs: 4, gpt_epochs: 15 } }
    const job = createRun(root, plan)
    await executeRun({ root, job, plan, config: { apiBase: `http://127.0.0.1:${port}`, apiToken: 'test', pollMs: 5 } })
    const finished = getRun(root, job.run_id)
    assert.equal(finished.status, 'failed')
    assert.match(finished.error, /OOM/)
    assert.ok(!calls.some((call) => call.includes('/api/v1/syntheses')))
  } finally {
    server.close()
    rmSync(root, { recursive: true, force: true })
  }
})
