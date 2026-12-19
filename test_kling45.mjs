import assert from 'node:assert/strict'
import test from 'node:test'

import {
  buildDownloadHeaders,
  buildKling45Payload,
  generateKling45Video,
  parseCliArgs,
} from './kling45.mjs'

test('validates duration, prompt cap, and endImageUrl dependency', () => {
  assert.throws(() => buildKling45Payload({ prompt: 'x', duration: 46 }), /4\.\.45/)
  assert.throws(() => buildKling45Payload({ prompt: 'x'.repeat(2501), duration: 5 }), /2500/)
  assert.throws(() => buildKling45Payload({ prompt: 'x', endImageUrl: 'https://example.com/end.png' }), /requires startImageUrl/)

  const ok = buildKling45Payload({
    prompt: 'continuous 45s shot',
    duration: 45,
    startImageUrl: 'https://example.com/start.png',
    endImageUrl: 'https://example.com/end.png',
  })
  assert.equal(ok.resolution, '1080P')
  assert.equal(ok.duration, 45)
})

test('strips Bearer token from third-party CDN download URLs', () => {
  const trusted = buildDownloadHeaders('https://modelpop.dev/v1/media/o/k45.mp4', 'sk-secret')
  assert.equal(trusted.Authorization, 'Bearer sk-secret')
  const external = buildDownloadHeaders('https://r2.external-cdn.net/k45.mp4', 'sk-secret')
  assert.equal(external.Authorization, undefined)
})

test('recovers from ECONNRESET during 15-min poll queue and enforces bounded timeout', async () => {
  let step = 0
  const mockFetch = async (_url, init) => {
    step++
    if (step === 1) {
      assert.equal(init.method, 'POST')
      return { ok: true, status: 200, text: async () => JSON.stringify({ id: 'k_ok', status: 'queued' }) }
    }
    if (step === 2) {
      throw new TypeError('fetch failed: ECONNRESET')
    }
    return {
      ok: true,
      status: 200,
      text: async () => JSON.stringify({ id: 'k_ok', status: 'completed', video_url: 'https://modelpop.dev/v1/media/o/k_ok.mp4' }),
    }
  }

  const out = await generateKling45Video({
    prompt: 'resilience test',
    duration: 15,
    apiKey: 'sk-test',
    pollIntervalMs: 1,
    timeoutMs: 2000,
    fetchImpl: mockFetch,
    sleepImpl: async () => {},
  })
  assert.equal(out.taskId, 'k_ok')
  assert.equal(out.status, 'completed')

  await assert.rejects(
    () =>
      generateKling45Video({
        prompt: 'timeout test',
        apiKey: 'sk-test',
        pollIntervalMs: 5,
        timeoutMs: 15,
        fetchImpl: async () => ({ ok: true, status: 200, text: async () => JSON.stringify({ id: 'k_slow', status: 'queued' }) }),
      }),
    (err) => err.name === 'TimeoutError'
  )
})

test('parses CLI --timeout flag in seconds to timeoutMs', () => {
  const cli = parseCliArgs(['--prompt', 'hello', '--duration', '45', '--timeout', '1800'])
  assert.equal(cli.timeoutMs, 1_800_000)
  assert.equal(cli.duration, 45)
})
