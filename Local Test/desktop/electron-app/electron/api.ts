import { mkdir, unlink, writeFile, readFile } from 'node:fs/promises'
import { dirname, join } from 'node:path'
import { safeStorage } from 'electron'

export type ActivityLabel = 'productive' | 'media' | 'gaming'
export type TrackingMode = ActivityLabel | 'auto'

export interface HistoryFilters {
  page: number
  pageSize: number
  label?: ActivityLabel
  date?: string
}

export interface AdminSessionFilters {
  page: number
  pageSize: number
  activeOnly?: boolean
}

export interface AdminActivityFilters {
  userId?: string
  label?: ActivityLabel
  date?: string
}

export interface AdminUserUpdate {
  role?: 'user' | 'admin'
  is_active?: boolean
}

class BackendError extends Error {
  constructor(
    message: string,
    readonly statusCode: number,
  ) {
    super(message)
  }
}

export class BackendApi {
  private readonly baseUrl = (
    process.env.SCREEN_TRACKER_API_URL ?? 'http://127.0.0.1:8000/api/v1'
  ).replace(/\/+$/, '')
  private readonly tokenPath: string
  private token: string | null = null

  constructor(userDataPath: string) {
    this.tokenPath = join(userDataPath, 'auth-token.bin')
  }

  async initialize(): Promise<void> {
    if (!(await safeStorage.isAsyncEncryptionAvailable())) return
    try {
      const encryptedToken = await readFile(this.tokenPath)
      const decrypted = await safeStorage.decryptStringAsync(encryptedToken)
      this.token = decrypted.result
      // Electron can request re-encryption when its storage key changes.
      if (decrypted.shouldReEncrypt) {
        await writeFile(
          this.tokenPath,
          await safeStorage.encryptStringAsync(decrypted.result),
        )
      }
    } catch (error) {
      if (isNodeError(error) && error.code === 'ENOENT') return
      throw error
    }
  }

  async register(input: { email: string; password: string; name: string }): Promise<User> {
    const result = await this.request<AuthResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(input),
    })
    await this.saveToken(result.access_token)
    return result.user
  }

  async login(input: { email: string; password: string }): Promise<User> {
    const result = await this.request<AuthResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(input),
    })
    await this.saveToken(result.access_token)
    return result.user
  }

  async restoreSession(): Promise<User | null> {
    if (!this.token) return null
    try {
      return await this.request<User>('/auth/me')
    } catch (error) {
      if (
        error instanceof BackendError &&
        (error.statusCode === 401 || error.statusCode === 403)
      ) {
        await this.clearToken()
        return null
      }
      throw error
    }
  }

  async logout(): Promise<void> {
    await this.clearToken()
  }

  dailyAnalytics(day: string): Promise<DailyAnalytics> {
    return this.request(`/analytics/daily?date=${encodeURIComponent(day)}`)
  }

  weeklyAnalytics(weekStart: string): Promise<WeeklyAnalytics> {
    return this.request(`/analytics/weekly?week_start=${encodeURIComponent(weekStart)}`)
  }

  screenshotHistory(filters: HistoryFilters): Promise<HistoryResponse> {
    const params = new URLSearchParams({
      page: String(filters.page),
      page_size: String(filters.pageSize),
    })
    if (filters.label) params.set('label', filters.label)
    if (filters.date) params.set('date', filters.date)
    return this.request(`/screenshots?${params.toString()}`)
  }

  async screenshotThumbnail(screenshotId: string): Promise<string> {
    return this.imageDataUrl(
      `/screenshots/${encodeURIComponent(screenshotId)}/image?thumbnail=true`,
    )
  }

  async profilePicture(userId: string): Promise<string> {
    return this.imageDataUrl(`/users/${encodeURIComponent(userId)}/profile-picture`)
  }

  async uploadProfilePicture(image: Uint8Array, contentType: string): Promise<User> {
    const imageBuffer = new ArrayBuffer(image.byteLength)
    new Uint8Array(imageBuffer).set(image)
    const form = new FormData()
    form.append('file', new Blob([imageBuffer], { type: contentType }), profileFilename(contentType))
    return this.request('/users/me/profile-picture', { method: 'POST', body: form })
  }

  deleteProfilePicture(): Promise<User> {
    return this.request('/users/me/profile-picture', { method: 'DELETE' })
  }

  adminUsers(filters: { page: number; pageSize: number; search?: string }): Promise<UserList> {
    const params = new URLSearchParams({
      page: String(filters.page),
      page_size: String(filters.pageSize),
    })
    if (filters.search) params.set('search', filters.search)
    return this.request(`/admin/users?${params.toString()}`)
  }

  adminOverview(day?: string): Promise<AdminOverview> {
    const query = day ? `?date=${encodeURIComponent(day)}` : ''
    return this.request(`/admin/overview${query}`)
  }

  adminSessions(filters: AdminSessionFilters): Promise<AdminSessionResponse> {
    const params = new URLSearchParams({
      page: String(filters.page),
      page_size: String(filters.pageSize),
      active_only: String(filters.activeOnly ?? false),
    })
    return this.request(`/admin/sessions?${params.toString()}`)
  }

  updateAdminUser(userId: string, update: AdminUserUpdate): Promise<User> {
    return this.request(`/admin/users/${encodeURIComponent(userId)}`, {
      method: 'PATCH',
      body: JSON.stringify(update),
    })
  }

  async exportAdminActivities(filters: AdminActivityFilters): Promise<string> {
    const params = new URLSearchParams()
    if (filters.userId) params.set('user_id', filters.userId)
    if (filters.label) params.set('label', filters.label)
    if (filters.date) params.set('date', filters.date)
    const response = await this.requestResponse(`/admin/activities/export?${params.toString()}`)
    return response.text()
  }

  adminActivities(filters: {
    page: number
    pageSize: number
    userId?: string
    label?: ActivityLabel
    date?: string
  }): Promise<AdminActivityResponse> {
    const params = new URLSearchParams({
      page: String(filters.page),
      page_size: String(filters.pageSize),
    })
    if (filters.userId) params.set('user_id', filters.userId)
    if (filters.label) params.set('label', filters.label)
    if (filters.date) params.set('date', filters.date)
    return this.request(`/admin/activities?${params.toString()}`)
  }

  async adminActivityThumbnail(activityId: string): Promise<string> {
    return this.imageDataUrl(
      `/admin/activities/${encodeURIComponent(activityId)}/image?thumbnail=true`,
    )
  }

  async startSession(): Promise<TrackingSession> {
    return this.request('/sessions/start', {
      method: 'POST',
      body: JSON.stringify({ device_name: 'Desktop' }),
    })
  }

  async endSession(sessionId: string): Promise<void> {
    await this.request(`/sessions/${encodeURIComponent(sessionId)}/end`, {
      method: 'PATCH',
      body: JSON.stringify({}),
    })
  }

  async createActivity(
    sessionId: string,
    label: ActivityLabel,
    confidence: number,
    capturedAt: string,
  ): Promise<{ id: string }> {
    return this.request('/activities', {
      method: 'POST',
      body: JSON.stringify({
        session_id: sessionId,
        label,
        confidence,
        captured_at: capturedAt,
      }),
    })
  }

  async uploadScreenshot(activityId: string, image: Buffer): Promise<void> {
    const form = new FormData()
    form.append('activity_id', activityId)
    const imageBuffer = new ArrayBuffer(image.byteLength)
    new Uint8Array(imageBuffer).set(image)
    form.append('file', new Blob([imageBuffer], { type: 'image/png' }), 'capture.png')
    await this.request('/screenshots/upload', {
      method: 'POST',
      body: form,
    })
  }

  private async saveToken(token: string): Promise<void> {
    this.token = token
    if (await safeStorage.isAsyncEncryptionAvailable()) {
      await mkdir(dirname(this.tokenPath), { recursive: true })
      await writeFile(this.tokenPath, await safeStorage.encryptStringAsync(token))
    }
  }

  private async clearToken(): Promise<void> {
    this.token = null
    try {
      await unlink(this.tokenPath)
    } catch (error) {
      if (!isNodeError(error) || error.code !== 'ENOENT') throw error
    }
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const response = await this.requestResponse(path, init)
    if (response.status === 204) return undefined as T
    return (await response.json()) as T
  }

  private async imageDataUrl(path: string): Promise<string> {
    const response = await this.requestResponse(path)
    const image = Buffer.from(await response.arrayBuffer()).toString('base64')
    return `data:${response.headers.get('content-type') ?? 'image/jpeg'};base64,${image}`
  }

  private async requestResponse(path: string, init: RequestInit = {}): Promise<Response> {
    const headers = new Headers(init.headers)
    if (this.token) headers.set('Authorization', `Bearer ${this.token}`)
    // Let fetch add the multipart boundary for FormData; JSON bodies need an explicit type.
    if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json')
    }
    let response: Response
    try {
      response = await fetch(`${this.baseUrl}${path}`, { ...init, headers })
    } catch (error) {
      throw new Error(`Cannot reach the backend at ${this.baseUrl}: ${errorMessage(error)}`)
    }
    if (!response.ok) {
      const body = await response.text()
      let detail = body || `Request failed (${response.status})`
      try {
        const parsed: unknown = JSON.parse(body)
        if (isRecord(parsed) && typeof parsed.detail === 'string') detail = parsed.detail
      } catch {
        // Keep the response text when the backend does not return JSON.
      }
      throw new BackendError(detail, response.status)
    }
    return response
  }
}

interface AuthResponse {
  user: User
  access_token: string
}

interface User {
  id: string
  name: string
  email: string
  role: 'user' | 'admin'
  is_active: boolean
  profile_picture_url: string | null
}

interface AdminOverview {
  date: string
  user_count: number
  active_user_count: number
  inactive_user_count: number
  active_session_count: number
  session_count: number
  activity_count: number
  category_counts: Record<ActivityLabel, number>
  category_seconds: Record<ActivityLabel, number>
  average_confidence: number | null
  average_confidence_by_label: Record<ActivityLabel, number | null>
}

interface AdminSessionResponse {
  items: Array<{
    id: string
    user_id: string
    user_name: string
    user_email: string
    device_name: string | null
    started_at: string
    ended_at: string | null
    activity_count: number
  }>
  page: number
  page_size: number
  total: number
}

interface UserList {
  items: User[]
  page: number
  page_size: number
  total: number
}

interface AdminActivityResponse {
  items: Array<{
    id: string
    user_id: string
    user_name: string
    user_email: string
    label: ActivityLabel
    confidence: number
    captured_at: string
    screenshot_id: string | null
    file_size: number | null
  }>
  page: number
  page_size: number
  total: number
}

interface TrackingSession {
  id: string
  started_at: string
}

interface DailyAnalytics {
  date: string
  productive_sec: number
  media_sec: number
  gaming_sec: number
}

interface WeeklyAnalytics extends Omit<DailyAnalytics, 'date'> {
  week_start: string
  days: DailyAnalytics[]
}

interface HistoryResponse {
  items: Array<{
    id: string
    activity_id: string
    label: ActivityLabel
    confidence: number
    captured_at: string
    created_at: string
    file_size: number
    image_url: string
  }>
  page: number
  page_size: number
  total: number
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isNodeError(error: unknown): error is NodeJS.ErrnoException {
  return error instanceof Error && 'code' in error
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

function profileFilename(contentType: string): string {
  if (contentType === 'image/png') return 'profile.png'
  if (contentType === 'image/webp') return 'profile.webp'
  return 'profile.jpg'
}
