import type { DesktopBridge } from './types'

declare global {
  interface Window {
    screenTracker: DesktopBridge
  }
}

export {}
