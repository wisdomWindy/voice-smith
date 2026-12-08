export class ApiError extends Error {
  constructor(message, code = 'AUT-2000', status = 0, body = null) {
    super(message)
    this.code = code
    this.status = status
    this.body = body
  }
}

export function apiConfig(raw = {}) {
  return {
    apiBase: (raw.apiBase || process.env.VOICESMITH_API_BASE || 'http://127.0.0.1:9908').replace(/\/+$/, ''),
    apiToken: raw.apiToken || process.env.VOICESMITH_API_TOKEN || '',
    timeoutMs: Number(raw.requestTimeoutMs) || 24 * 3600_000,
  }
}

async function request(config, path, { method = 'GET', body, timeoutMs } = {}) {
  const api = apiConfig(config)
  if (!api.apiToken) throw new ApiError('VoiceSmith API token is not configured (set apiToken).', 'AUT-2001')
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs ?? api.timeoutMs)
  try {
    const response = await fetch(`${api.apiBase}${path}`, {
      method,
      headers: {
        Authorization: `Bearer ${api.apiToken}`,
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    })
    const text = await response.text()
    let payload = null
    try {
      payload = text ? JSON.parse(text) : null
    } catch {
      payload = text
    }
    if (!response.ok) {
      const detail = typeof payload === 'object' && payload?.detail ? payload.detail : text.slice(0, 500)
      throw new ApiError(`VoiceSmith API ${method} ${path} failed: ${detail}`, 'AUT-2003', response.status, payload)
    }
    return payload
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (error?.name === 'AbortError') throw new ApiError(`VoiceSmith API ${method} ${path} timed out`, 'AUT-2006')
    throw new ApiError(`VoiceSmith API ${method} ${path} failed: ${error?.message || String(error)}`, 'AUT-2003')
  } finally {
    clearTimeout(timer)
  }
}

export async function health(config) {
  return request(config, '/health', { timeoutMs: 10_000 })
}

export async function listVoices(config) {
  const payload = await request(config, '/api/v1/voices')
  return payload?.items || []
}

export async function createTask(config, body) {
  return request(config, '/api/v1/tasks', { method: 'POST', body })
}

export async function getTask(config, id) {
  return request(config, '/api/v1/tasks/' + encodeURIComponent(id))
}

export async function cancelTask(config, id) {
  return request(config, '/api/v1/tasks/' + encodeURIComponent(id) + '/cancel', { method: 'POST' })
}

export async function createTraining(config, body) {
  return request(config, '/api/v1/trainings', { method: 'POST', body })
}

export async function getTraining(config, id) {
  return request(config, `/api/v1/trainings/${encodeURIComponent(id)}`)
}

export async function cancelTraining(config, id) {
  return request(config, `/api/v1/trainings/${encodeURIComponent(id)}/cancel`, { method: 'POST' })
}

export async function publishTraining(config, id) {
  return request(config, `/api/v1/trainings/${encodeURIComponent(id)}/publish`, { method: 'POST' })
}

export async function createSynthesis(config, body) {
  return request(config, '/api/v1/syntheses', { method: 'POST', body })
}

export async function getSynthesis(config, id) {
  return request(config, `/api/v1/syntheses/${encodeURIComponent(id)}`)
}

export async function cancelSynthesis(config, id) {
  return request(config, `/api/v1/syntheses/${encodeURIComponent(id)}/cancel`, { method: 'POST' })
}

export { request }
