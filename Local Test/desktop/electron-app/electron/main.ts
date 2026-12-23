import { app, BrowserWindow, ipcMain } from 'electron'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { BackendApi, type ActivityLabel, type HistoryFilters, type TrackingMode } from './api.js'
import { TrackingManager } from './tracking.js'

const currentDirectory = dirname(fileURLToPath(import.meta.url))
let mainWindow: BrowserWindow | null = null
let backend: BackendApi
let tracking: TrackingManager
let isQuitting = false

function createWindow(): void {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 850,
    minWidth: 980,
    minHeight: 680,
    backgroundColor: '#171a20',
    title: 'Screen Activity Tracker',
    webPreferences: {
      preload: join(currentDirectory, 'preload.cjs'),
      // Renderer code can use only the explicit APIs exposed by preload.
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  })
  // Prevent renderer content from opening unsupervised windows.
  mainWindow.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  if (app.isPackaged) {
    void mainWindow.loadFile(join(currentDirectory, '../dist/index.html'))
  } else {
    void mainWindow.loadURL('http://127.0.0.1:5173')
  }
  mainWindow.on('closed', () => {
    mainWindow = null
  })
}

ipcMain.handle('auth:register', (_event, input: unknown) => {
  const fields = record(input)
  return backend.register({
    name: requiredString(fields.name, 'Name', 120),
    email: requiredString(fields.email, 'Email', 254),
    password: requiredString(fields.password, 'Password', 128, false),
  })
})

ipcMain.handle('auth:login', (_event, input: unknown) => {
  const fields = record(input)
  return backend.login({
    email: requiredString(fields.email, 'Email', 254),
    password: requiredString(fields.password, 'Password', 128, false),
  })
})

ipcMain.handle('auth:restore', () => backend.restoreSession())
ipcMain.handle('auth:logout', async () => {
  // End tracking before clearing credentials so the session can be closed remotely.
  await tracking.stop()
  await backend.logout()
})
ipcMain.handle('analytics:daily', (_event, day: string) => backend.dailyAnalytics(day))
ipcMain.handle('analytics:weekly', (_event, weekStart: string) =>
  backend.weeklyAnalytics(weekStart),
)
ipcMain.handle('screenshots:list', (_event, filters: HistoryFilters) =>
  backend.screenshotHistory(filters),
)
ipcMain.handle('screenshots:thumbnail', (_event, screenshotId: string) =>
  backend.screenshotThumbnail(screenshotId),
)
ipcMain.handle('profile:picture', (_event, userId: string) => backend.profilePicture(userId))
ipcMain.handle('profile:upload', (_event, input: unknown) => {
  const fields = record(input)
  if (!(fields.image instanceof Uint8Array)) {
    throw new Error('Choose a valid profile picture.')
  }
  const contentType = requiredString(fields.contentType, 'Image type', 64)
  return backend.uploadProfilePicture(fields.image, contentType)
})
ipcMain.handle('profile:delete', () => backend.deleteProfilePicture())
ipcMain.handle('admin:users', (_event, filters: { page: number; pageSize: number; search?: string }) =>
  backend.adminUsers(filters),
)
ipcMain.handle('admin:overview', (_event, day?: string) => backend.adminOverview(day))
ipcMain.handle(
  'admin:sessions',
  (_event, filters: { page: number; pageSize: number; activeOnly?: boolean }) =>
    backend.adminSessions(filters),
)
ipcMain.handle(
  'admin:user:update',
  (_event, userId: string, update: { role?: 'user' | 'admin'; is_active?: boolean }) =>
    backend.updateAdminUser(userId, update),
)
ipcMain.handle(
  'admin:activities:export',
  (_event, filters: { userId?: string; label?: ActivityLabel; date?: string }) =>
    backend.exportAdminActivities(filters),
)
ipcMain.handle(
  'admin:activities',
  (_event, filters: {
    page: number
    pageSize: number
    userId?: string
    label?: ActivityLabel
    date?: string
  }) => backend.adminActivities(filters),
)
ipcMain.handle('admin:activity-thumbnail', (_event, activityId: string) =>
  backend.adminActivityThumbnail(activityId),
)
ipcMain.handle('tracking:start', (_event, mode: unknown) => tracking.start(trackingMode(mode)))
ipcMain.handle('tracking:stop', () => tracking.stop())

app.on('before-quit', (event) => {
  if (!tracking?.isActive || isQuitting) return
  // Delay quitting until the active session has been ended by the backend.
  event.preventDefault()
  isQuitting = true
  void tracking
    .stop()
    .catch((error: unknown) => console.error('Could not end the focus session:', error))
    .finally(() => app.quit())
})

app.whenReady().then(async () => {
  backend = new BackendApi(app.getPath('userData'))
  await backend.initialize()
  tracking = new TrackingManager(backend, () => mainWindow)
  createWindow()
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
  })
})

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit()
})

function record(value: unknown): Record<string, unknown> {
  // IPC payloads originate in the renderer, so validate them before using fields.
  if (typeof value !== 'object' || value === null) {
    throw new Error('Invalid request data.')
  }
  return value as Record<string, unknown>
}

function requiredString(
  value: unknown,
  label: string,
  maxLength: number,
  trim = true,
): string {
  const normalized = typeof value === 'string' && trim ? value.trim() : value
  if (
    typeof normalized !== 'string' ||
    normalized.length === 0 ||
    normalized.length > maxLength
  ) {
    throw new Error(`${label} is required and must be at most ${maxLength} characters.`)
  }
  return normalized
}

function trackingMode(value: unknown): TrackingMode {
  if (value === 'auto' || value === 'productive' || value === 'media' || value === 'gaming') {
    return value
  }
  throw new Error('Choose automatic detection or a valid activity category.')
}
