import {
  desktopCapturer,
  screen,
  type BrowserWindow,
  type DesktopCapturerSource,
} from 'electron'
import { BackendApi, type ActivityLabel, type TrackingMode } from './api.js'
import { foregroundWindowIds, predictActivity } from './modelApi.js'

export const CAPTURE_INTERVAL_MS = 10_000

export type TrackingEvent =
  | { type: 'capture'; label: ActivityLabel; capturedAt: string }
  | { type: 'error'; message: string }
  | { type: 'stopped' }

interface ActiveTracking {
  sessionId: string
  mode: TrackingMode
  label: ActivityLabel
  timer: NodeJS.Timeout | null
}

export class TrackingManager {
  private active: ActiveTracking | null = null

  constructor(
    private readonly api: BackendApi,
    private readonly getWindow: () => BrowserWindow | null,
  ) {}

  get isActive(): boolean {
    return this.active !== null
  }

  async start(
    mode: TrackingMode,
  ): Promise<{ sessionId: string; startedAt: string; label: ActivityLabel }> {
    if (this.active) throw new Error('A focus session is already active.')
    const session = await this.api.startSession()
    const state: ActiveTracking = {
      sessionId: session.id,
      mode,
      label: mode === 'auto' ? 'productive' : mode,
      timer: null,
    }
    this.active = state
    try {
      const capture = await this.captureAndUpload(state)
      this.emit({ type: 'capture', ...capture })
    } catch (error) {
      this.active = null
      try {
        await this.api.endSession(state.sessionId)
      } catch (closeError) {
        this.emit({ type: 'error', message: `Could not close the failed session: ${messageOf(closeError)}` })
      }
      throw error
    }
    this.scheduleNext(state)
    return { sessionId: session.id, startedAt: session.started_at, label: state.label }
  }

  async stop(): Promise<void> {
    const state = this.active
    if (!state) return
    this.active = null
    if (state.timer) clearTimeout(state.timer)
    await this.api.endSession(state.sessionId)
    this.emit({ type: 'stopped' })
  }

  private scheduleNext(state: ActiveTracking): void {
    if (this.active !== state) return
    // Schedule after a capture finishes so slow model/API requests cannot overlap.
    state.timer = setTimeout(() => {
      void this.captureAgain(state)
    }, CAPTURE_INTERVAL_MS)
  }

  private async captureAgain(state: ActiveTracking): Promise<void> {
    if (this.active !== state) return
    try {
      const capture = await this.captureAndUpload(state)
      this.emit({ type: 'capture', ...capture })
      this.scheduleNext(state)
    } catch (error) {
      this.emit({ type: 'error', message: `Tracking stopped: ${messageOf(error)}` })
      try {
        await this.stop()
      } catch (stopError) {
        this.emit({ type: 'error', message: `Could not end the session: ${messageOf(stopError)}` })
      }
    }
  }

  private async captureAndUpload(
    state: ActiveTracking,
  ): Promise<{ label: ActivityLabel; capturedAt: string }> {
    const appWindow = this.getWindow()
    const ownWindowId =
      appWindow && !appWindow.isDestroyed()
        ? nativeWindowId(appWindow)
        : null
    let foregroundIdsPromise: Promise<number[]> = Promise.resolve([])
    if (state.mode === 'auto') {
      if (ownWindowId === null) {
        throw new Error('Could not identify the tracker window for foreground detection.')
      }
      foregroundIdsPromise = foregroundWindowIds(ownWindowId)
    }

    // Fetch capture sources and the Windows foreground-window order concurrently.
    const [sources, foregroundIds] = await Promise.all([
      desktopCapturer.getSources({
        types: state.mode === 'auto' ? ['screen', 'window'] : ['screen'],
        thumbnailSize: { width: 1920, height: 1080 },
      }),
      foregroundIdsPromise,
    ])
    const primaryDisplayId = String(screen.getPrimaryDisplay().id)
    const screenSource =
      sources.find((candidate) => candidate.display_id === primaryDisplayId) ?? sources[0]
    if (!screenSource || screenSource.thumbnail.isEmpty()) {
      throw new Error('No screen capture source is available.')
    }

    const foregroundSource =
      state.mode === 'auto'
        ? findForegroundSource(sources, foregroundIds)
        : null

    const capturedAt = new Date().toISOString()
    // The full display is retained for history; only the foreground window is classified.
    const fullScreenImage = screenSource.thumbnail.toPNG()
    let prediction: { label: ActivityLabel; confidence: number }
    if (state.mode === 'auto') {
      if (!foregroundSource || foregroundSource.thumbnail.isEmpty()) {
        throw new Error('Could not capture the active app window. Keep it visible and try again.')
      }
      prediction = await predictActivity(foregroundSource.thumbnail.toPNG())
    } else {
      prediction = { label: state.mode, confidence: 1 }
    }
    const activity = await this.api.createActivity(
      state.sessionId,
      prediction.label,
      prediction.confidence,
      capturedAt,
    )
    // Store the full-screen evidence against the activity that carries the prediction.
    await this.api.uploadScreenshot(activity.id, fullScreenImage)
    state.label = prediction.label
    return { label: prediction.label, capturedAt }
  }

  private emit(event: TrackingEvent): void {
    const window = this.getWindow()
    if (window && !window.isDestroyed()) {
      window.webContents.send('tracking:event', event)
    }
  }
}

function nativeWindowId(window: BrowserWindow): number {
  const handle = window.getNativeWindowHandle()
  return handle.length >= 8 ? Number(handle.readBigUInt64LE()) : handle.readUInt32LE()
}

function findForegroundSource(
  sources: DesktopCapturerSource[],
  foregroundIds: number[],
): DesktopCapturerSource | undefined {
  for (const windowId of foregroundIds) {
    const source = sources.find(
      (candidate) => sourceWindowId(candidate.id) === String(windowId),
    )
    if (source && !source.thumbnail.isEmpty()) return source
  }
  return undefined
}

function sourceWindowId(sourceId: string): string | null {
  return /^window:(\d+):\d+$/.exec(sourceId)?.[1] ?? null
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}
