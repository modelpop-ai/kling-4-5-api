#!/usr/bin/env node
/**
 * Zero-dependency Node.js 18+ SDK & CLI for Kling 4.5 Preview (1080P, 4–45s, $0.149/s) via ModelPop AI.
 */

import fs from 'node:fs'
import path from 'node:path'
import crypto from 'node:crypto'
import { fileURLToPath } from 'node:url'

const BASE_URL = (process.env.MODELPOP_BASE_URL || 'https://modelpop.dev').replace(/\/+$/, '')
const MODEL_ID = 'kling-4.5-preview'
const MAX_PROMPT_CHARS = 2500
const DONE = new Set(['completed', 'succeeded', 'success', 'done'])
const FAIL = new Set(['failed', 'fail', 'failure', 'error', 'expired', 'cancelled', 'canceled'])
const TRANSIENT_STATUS = new Set([429, 500, 502, 503, 504])

export function isTrustedAuthUrl(targetUrl, baseUrl = BASE_URL) {
  try {
    const parsed = new URL(targetUrl)
    if (parsed.protocol !== 'https:') return false
    const host = parsed.hostname.toLowerCase().replace(/\.$/, '')
    const baseHost = new URL(baseUrl).hostname.toLowerCase().replace(/\.$/, '')
    return host === 'modelpop.dev' || host.endsWith('.modelpop.dev') || (Boolean(baseHost) && host === baseHost)
  } catch {
    return false
  }
}

export function buildDownloadHeaders(downloadUrl, apiKey, baseUrl = BASE_URL) {
  const headers = { 'User-Agent': 'kling-4-5-api-node/1.1.0' }
  if (isTrustedAuthUrl(downloadUrl, baseUrl)) {
    headers.Authorization = `Bearer ${apiKey}`
  }
  return headers
}

function buildRequestSignal(requestTimeoutMs) {
  if (typeof AbortSignal !== 'undefined' && typeof AbortSignal.timeout === 'function' && requestTimeoutMs > 0) {
    return AbortSignal.timeout(requestTimeoutMs)
  }
  return undefined
}

export function buildKling45Payload({
  prompt,
  duration = 5,
  aspectRatio = '16:9',
  startImageUrl = '',
  endImageUrl = '',
}) {
  const cleanPrompt = String(prompt || '').trim()
  if (!cleanPrompt) throw new Error('Prompt is required.')
  if (cleanPrompt.length > MAX_PROMPT_CHARS) {
    throw new Error(`kling-4.5-preview prompt max length is ${MAX_PROMPT_CHARS} chars (got ${cleanPrompt.length}).`)
  }
  if (!Number.isInteger(duration) || duration < 4 || duration > 45) {
    throw new Error(`kling-4.5-preview requires integer duration 4..45s (got ${duration}).`)
  }
  const cleanStart = String(startImageUrl || '').trim()
  const cleanEnd = String(endImageUrl || '').trim()
  if (cleanStart && !/^https:\/\//i.test(cleanStart)) throw new Error('startImageUrl must be a public https:// URL.')
  if (cleanEnd && !/^https:\/\//i.test(cleanEnd)) throw new Error('endImageUrl must be a public https:// URL.')
  if (cleanEnd && !cleanStart) {
    throw new Error('kling-4.5-preview requires startImageUrl whenever endImageUrl is provided.')
  }

  const body = {
    model: MODEL_ID,
    prompt: cleanPrompt,
    duration,
    seconds: String(duration),
    resolution: '1080P',
    generate_audio: true,
  }
  const cleanRatio = String(aspectRatio || '').trim()
  if (cleanRatio) body.aspect_ratio = cleanRatio
  if (cleanStart) body.start_image_url = cleanStart
  if (cleanEnd) body.end_image_url = cleanEnd
  return body
}

function extractVideoUrl(obj) {
  if (!obj || typeof obj !== 'object') return ''
  for (const k of ['url', 'video_url', 'output_url']) {
    if (typeof obj[k] === 'string' && /^https:\/\//i.test(obj[k])) return obj[k]
  }
  for (const k of ['video', 'output', 'result', 'data', 'file']) {
    const found = extractVideoUrl(obj[k])
    if (found) return found
  }
  return ''
}

const defaultSleep = (ms) => new Promise((r) => setTimeout(r, ms))

export async function generateKling45Video(opts) {
  const fetchImpl = opts.fetchImpl || fetch
  const sleepImpl = opts.sleepImpl || defaultSleep
  const root = (opts.baseUrl || BASE_URL).replace(/\/+$/, '')
  const apiKey = (opts.apiKey || process.env.MODELPOP_API_KEY || '').trim()
  if (!apiKey) throw new Error('Set MODELPOP_API_KEY (create one at https://modelpop.dev).')

  const payload = buildKling45Payload(opts)
  const idemKey = opts.idempotencyKey || `k45-${crypto.randomBytes(8).toString('hex')}`
  const pollIntervalMs = opts.pollIntervalMs ?? 15_000
  const timeoutMs = opts.timeoutMs ?? 1_200_000
  const requestTimeoutMs = opts.requestTimeoutMs ?? 60_000

  let created = null
  let lastErr = null
  for (let attempt = 0; attempt < 3; attempt++) {
    let res
    try {
      res = await fetchImpl(`${root}/v1/videos`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${apiKey}`,
          'Content-Type': 'application/json',
          Accept: 'application/json',
          'Idempotency-Key': idemKey,
          'User-Agent': 'kling-4-5-api-node/1.1.0',
        },
        body: JSON.stringify(payload),
        signal: buildRequestSignal(requestTimeoutMs),
      })
    } catch (err) {
      lastErr = err
      if (attempt < 2) {
        await sleepImpl(Math.min(3000 * (attempt + 1), pollIntervalMs))
        continue
      }
      throw new Error(`Kling 4.5 create network/timeout error after retries: ${err?.message || err}`)
    }

    const text = await res.text()
    try {
      const json = JSON.parse(text)
      if (!res.ok) {
        if (TRANSIENT_STATUS.has(res.status) && attempt < 2) {
          lastErr = new Error(`Transient HTTP ${res.status}`)
          await sleepImpl(Math.min(3000 * (attempt + 1), pollIntervalMs))
          continue
        }
        throw new Error(`HTTP ${res.status}: ${JSON.stringify(json)}`)
      }
      created = json
      break
    } catch (err) {
      if (err instanceof SyntaxError && TRANSIENT_STATUS.has(res.status) && attempt < 2) {
        lastErr = new Error(`Transient HTTP ${res.status} non-JSON`)
        await sleepImpl(Math.min(3000 * (attempt + 1), pollIntervalMs))
        continue
      }
      throw err
    }
  }
  if (!created) throw lastErr || new Error('Kling 4.5 create failed.')

  const taskId = String(created.id || created.task_id || created?.data?.id || '').trim()
  if (!taskId) throw new Error(`Missing task id: ${JSON.stringify(created)}`)

  let state = created
  let lastStatus = String(state.status || state?.data?.status || 'submitted').toLowerCase()
  const deadline = Date.now() + timeoutMs

  while (Date.now() < deadline) {
    if (DONE.has(lastStatus)) {
      if (state.error) throw new Error(`Kling 4.5 task ${taskId} returned error (auto $0 refunded): ${JSON.stringify(state)}`)
      return {
        model: MODEL_ID,
        taskId,
        idempotencyKey: idemKey,
        status: lastStatus,
        videoUrl: extractVideoUrl(state) || `${root}/v1/videos/${taskId}/content`,
        raw: state,
      }
    }
    if (FAIL.has(lastStatus)) {
      throw new Error(`Kling 4.5 task ${taskId} failed (auto $0 refunded): ${JSON.stringify(state)}`)
    }
    await sleepImpl(pollIntervalMs)
    let pollRes
    try {
      pollRes = await fetchImpl(`${root}/v1/videos/${taskId}`, {
        headers: { Authorization: `Bearer ${apiKey}`, Accept: 'application/json' },
        signal: buildRequestSignal(requestTimeoutMs),
      })
    } catch {
      // Transient TCP reset / ECONNRESET / single-request timeout during 5-15 min queue — keep polling until deadline
      continue
    }
    const pollText = await pollRes.text()
    if (TRANSIENT_STATUS.has(pollRes.status)) continue
    let parsedPoll
    try {
      parsedPoll = JSON.parse(pollText)
    } catch {
      continue
    }
    if (!pollRes.ok) throw new Error(`Poll HTTP ${pollRes.status}: ${JSON.stringify(parsedPoll)}`)
    state = parsedPoll
    lastStatus = String(state.status || state?.data?.status || '').toLowerCase()
  }

  const err = new Error(
    `Timed out after ${Math.round(timeoutMs / 1000)}s waiting for Kling 4.5 task ${taskId} (lastStatus=${lastStatus}). Poll GET ${root}/v1/videos/${taskId} before retrying.`
  )
  err.name = 'TimeoutError'
  throw err
}

export function parseCliArgs(argv) {
  const get = (flag, fallback = '') => {
    const i = argv.indexOf(flag)
    return i >= 0 && i + 1 < argv.length ? argv[i + 1] : fallback
  }
  const timeoutSec = Number(get('--timeout', '1200'))
  return {
    prompt: get('--prompt'),
    duration: Number(get('--duration', '5')),
    aspectRatio: get('--ratio', '16:9'),
    startImageUrl: get('--start-image', ''),
    endImageUrl: get('--end-image', ''),
    idempotencyKey: get('--idempotency-key', '') || undefined,
    timeoutMs: Number.isFinite(timeoutSec) && timeoutSec > 0 ? timeoutSec * 1000 : 1_200_000,
    out: get('--out', ''),
  }
}

const isMain = Boolean(process.argv[1]) && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)
if (isMain) {
  const cli = parseCliArgs(process.argv.slice(2))
  if (!cli.prompt) {
    console.error('Usage: node kling45.mjs --prompt "..." [--duration 10] [--ratio 16:9] [--start-image https://...] [--end-image https://...] [--timeout 1200] [--out out.mp4]')
    process.exit(1)
  }
  const res = await generateKling45Video(cli)
  if (cli.out) {
    const dl = await fetch(res.videoUrl, {
      headers: buildDownloadHeaders(res.videoUrl, process.env.MODELPOP_API_KEY || '', BASE_URL),
      signal: buildRequestSignal(180_000),
    })
    if (!dl.ok) throw new Error(`Download failed HTTP ${dl.status}`)
    fs.writeFileSync(cli.out, Buffer.from(await dl.arrayBuffer()))
    res.savedFile = cli.out
  }
  const { raw: _raw, ...summary } = res
  console.log(JSON.stringify(summary, null, 2))
}
