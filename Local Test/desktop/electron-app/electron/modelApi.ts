import type { ActivityLabel } from './api.js'

export interface ActivityPrediction {
  label: ActivityLabel
  confidence: number
}

const configuredModelUrl = (
  process.env.SCREEN_TRACKER_MODEL_URL ?? 'http://127.0.0.1:8001'
).replace(/\/+$/, '')
const modelBaseUrl = configuredModelUrl.replace(/\/predict$/i, '')

export async function foregroundWindowIds(excludedWindowId: number): Promise<number[]> {
  const params = new URLSearchParams({ excluded_window_id: String(excludedWindowId) })
  const result = await requestModel(`/foreground-windows?${params.toString()}`)
  // Treat model-service JSON as untrusted input before using IDs to select capture sources.
  if (
    !isRecord(result) ||
    !Array.isArray(result.window_ids) ||
    !result.window_ids.every(
      (windowId) => Number.isSafeInteger(windowId) && Number(windowId) > 0,
    )
  ) {
    throw new Error('Model API returned invalid foreground-window data.')
  }
  return result.window_ids
}

export async function predictActivity(image: Buffer): Promise<ActivityPrediction> {
  const form = new FormData()
  const imageBuffer = new ArrayBuffer(image.byteLength)
  new Uint8Array(imageBuffer).set(image)
  form.append('file', new Blob([imageBuffer], { type: 'image/png' }), 'capture.png')

  const result = await requestModel('/predict', { method: 'POST', body: form })
  // Validate the response shape and probability range before persisting a prediction.
  if (
    !isRecord(result) ||
    !isActivityLabel(result.label) ||
    typeof result.confidence !== 'number' ||
    !Number.isFinite(result.confidence) ||
    result.confidence < 0 ||
    result.confidence > 1
  ) {
    throw new Error('Model API returned an invalid prediction.')
  }
  return { label: result.label, confidence: result.confidence }
}

async function requestModel(path: string, init: RequestInit = {}): Promise<unknown> {
  let response: Response
  try {
    response = await fetch(`${modelBaseUrl}${path}`, {
      ...init,
      // Model startup/inference can take longer than ordinary backend requests.
      signal: AbortSignal.timeout(120_000),
    })
  } catch (error) {
    throw new Error(`Cannot reach the model API at ${modelBaseUrl}: ${messageOf(error)}`)
  }

  if (!response.ok) {
    const body = await response.text()
    let detail = body || `Request failed (${response.status})`
    try {
      const parsed: unknown = JSON.parse(body)
      if (isRecord(parsed) && typeof parsed.detail === 'string') detail = parsed.detail
    } catch {
      // Keep the response text when the model API does not return JSON.
    }
    throw new Error(`Model API error: ${detail}`)
  }
  return response.json()
}

function isActivityLabel(value: unknown): value is ActivityLabel {
  return value === 'productive' || value === 'media' || value === 'gaming'
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}
