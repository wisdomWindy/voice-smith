import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { createServer } from 'node:http'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { ensureModels } from '../lib/download.mjs'

function listen(server) {
  return new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server.address().port)))
}

test('ensureModels downloads, verifies sha256 and writes the target file', async () => {
  const content = Buffer.from('fake-v4-weights')
  const sha = createHash('sha256').update(content).digest('hex')
  const server = createServer((request, response) => {
    if (request.url === '/s1v3.ckpt') {
      response.writeHead(200, { 'content-type': 'application/octet-stream', 'content-length': content.length })
      response.end(content)
      return
    }
    response.writeHead(404)
    response.end('not found')
  })
  const port = await listen(server)
  const root = mkdtempSync(join(tmpdir(), 'sovits-download-'))
  try {
    const result = await ensureModels(root, {
      items: [{
        id: 'gpt',
        file: 's1v3.ckpt',
        sha256: sha,
        urls: [`http://127.0.0.1:${port}/s1v3.ckpt`],
      }],
    })
    assert.equal(result.items[0].ok, true)
    assert.equal(result.items[0].sha256_verified, true)
    assert.deepEqual(readFileSync(join(root, 's1v3.ckpt')), content)
  } finally {
    server.close()
    rmSync(root, { recursive: true, force: true })
  }
})

test('ensureModels rejects a corrupt download and leaves no target', async () => {
  const server = createServer((_request, response) => {
    response.writeHead(200, { 'content-type': 'application/octet-stream' })
    response.end('corrupt')
  })
  const port = await listen(server)
  const root = mkdtempSync(join(tmpdir(), 'sovits-download-'))
  try {
    const result = await ensureModels(root, {
      items: [{ id: 'gpt', file: 's1v3.ckpt', sha256: '0'.repeat(64), urls: [`http://127.0.0.1:${port}/x`] }],
    })
    assert.equal(result.items[0].ok, false)
    assert.match(result.items[0].errors[0], /sha256 mismatch/)
  } finally {
    server.close()
    rmSync(root, { recursive: true, force: true })
  }
})
