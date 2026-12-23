import electron = require('electron')
import type { IpcRendererEvent } from 'electron'

const { ipcRenderer } = electron

type ActivityLabel = 'productive' | 'media' | 'gaming'
type TrackingMode = ActivityLabel | 'auto'

interface TrackingEvent {
  type: 'capture' | 'error' | 'stopped'
  label?: ActivityLabel
  capturedAt?: string
  message?: string
}

const screenTracker = {
  register: (input: { name: string; email: string; password: string }) =>
    ipcRenderer.invoke('auth:register', input),
  login: (input: { email: string; password: string }) =>
    ipcRenderer.invoke('auth:login', input),
  restoreSession: () => ipcRenderer.invoke('auth:restore'),
  logout: () => ipcRenderer.invoke('auth:logout'),
  dailyAnalytics: (date: string) => ipcRenderer.invoke('analytics:daily', date),
  weeklyAnalytics: (weekStart: string) =>
    ipcRenderer.invoke('analytics:weekly', weekStart),
  screenshotHistory: (filters: {
    page: number
    pageSize: number
    label?: ActivityLabel
    date?: string
  }) => ipcRenderer.invoke('screenshots:list', filters),
  screenshotThumbnail: (id: string) => ipcRenderer.invoke('screenshots:thumbnail', id),
  profilePicture: (userId: string) => ipcRenderer.invoke('profile:picture', userId),
  uploadProfilePicture: (image: Uint8Array, contentType: string) =>
    ipcRenderer.invoke('profile:upload', { image, contentType }),
  deleteProfilePicture: () => ipcRenderer.invoke('profile:delete'),
  adminUsers: (filters: { page: number; pageSize: number; search?: string }) =>
    ipcRenderer.invoke('admin:users', filters),
  adminOverview: (date?: string) => ipcRenderer.invoke('admin:overview', date),
  adminSessions: (filters: {
    page: number
    pageSize: number
    activeOnly?: boolean
  }) => ipcRenderer.invoke('admin:sessions', filters),
  updateAdminUser: (userId: string, update: { role?: 'user' | 'admin'; is_active?: boolean }) =>
    ipcRenderer.invoke('admin:user:update', userId, update),
  exportAdminActivities: (filters: {
    userId?: string
    label?: ActivityLabel
    date?: string
  }) => ipcRenderer.invoke('admin:activities:export', filters),
  adminActivities: (filters: {
    page: number
    pageSize: number
    userId?: string
    label?: ActivityLabel
    date?: string
  }) => ipcRenderer.invoke('admin:activities', filters),
  adminActivityThumbnail: (activityId: string) =>
    ipcRenderer.invoke('admin:activity-thumbnail', activityId),
  startTracking: (mode: TrackingMode) => ipcRenderer.invoke('tracking:start', mode),
  stopTracking: () => ipcRenderer.invoke('tracking:stop'),
  onTrackingEvent: (callback: (event: TrackingEvent) => void) => {
    const listener = (_ipcEvent: IpcRendererEvent, event: TrackingEvent) => callback(event)
    ipcRenderer.on('tracking:event', listener)
    // Let React remove this exact listener when it unsubscribes or unmounts.
    return () => ipcRenderer.removeListener('tracking:event', listener)
  },
}

// Expose only the app's approved IPC methods, not ipcRenderer itself.
electron.contextBridge.exposeInMainWorld('screenTracker', screenTracker)
