export type ActivityLabel = 'productive' | 'media' | 'gaming'
export type TrackingMode = ActivityLabel | 'auto'
export type AppView = 'overview' | 'screenshots' | 'settings' | 'admin' | 'admin-overview'

export interface User {
  id: string
  name: string
  email: string
  role: 'user' | 'admin'
  is_active: boolean
  profile_picture_url: string | null
}

export interface DailyAnalytics {
  date: string
  productive_sec: number
  media_sec: number
  gaming_sec: number
}

export interface WeeklyAnalytics extends Omit<DailyAnalytics, 'date'> {
  week_start: string
  days: DailyAnalytics[]
}

export interface ScreenshotHistoryItem {
  id: string
  activity_id: string
  label: ActivityLabel
  confidence: number
  captured_at: string
  created_at: string
  file_size: number
  image_url: string
  preview?: string
}

export interface HistoryResponse {
  items: ScreenshotHistoryItem[]
  page: number
  page_size: number
  total: number
}

export interface AdminActivity {
  id: string
  user_id: string
  user_name: string
  user_email: string
  label: ActivityLabel
  confidence: number
  captured_at: string
  screenshot_id: string | null
  file_size: number | null
  preview?: string
  previewError?: string
}

export interface AdminActivityResponse {
  items: AdminActivity[]
  page: number
  page_size: number
  total: number
}

export interface AdminOverview {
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

export interface AdminSession {
  id: string
  user_id: string
  user_name: string
  user_email: string
  device_name: string | null
  started_at: string
  ended_at: string | null
  activity_count: number
}

export interface AdminSessionsResponse {
  items: AdminSession[]
  page: number
  page_size: number
  total: number
}

export type TrackingEvent =
  | { type: 'capture'; label: ActivityLabel; capturedAt: string }
  | { type: 'error'; message: string }
  | { type: 'stopped' }

export interface DesktopBridge {
  register(input: { name: string; email: string; password: string }): Promise<User>
  login(input: { email: string; password: string }): Promise<User>
  restoreSession(): Promise<User | null>
  logout(): Promise<void>
  dailyAnalytics(date: string): Promise<DailyAnalytics>
  weeklyAnalytics(weekStart: string): Promise<WeeklyAnalytics>
  screenshotHistory(filters: {
    page: number
    pageSize: number
    label?: ActivityLabel
    date?: string
  }): Promise<HistoryResponse>
  screenshotThumbnail(id: string): Promise<string>
  profilePicture(userId: string): Promise<string>
  uploadProfilePicture(image: Uint8Array, contentType: string): Promise<User>
  deleteProfilePicture(): Promise<User>
  adminUsers(filters: { page: number; pageSize: number; search?: string }): Promise<{
    items: User[]
    page: number
    page_size: number
    total: number
  }>
  adminOverview(date?: string): Promise<AdminOverview>
  adminSessions(filters: {
    page: number
    pageSize: number
    activeOnly?: boolean
  }): Promise<AdminSessionsResponse>
  updateAdminUser(
    userId: string,
    update: { role?: 'user' | 'admin'; is_active?: boolean },
  ): Promise<User>
  exportAdminActivities(filters: {
    userId?: string
    label?: ActivityLabel
    date?: string
  }): Promise<string>
  adminActivities(filters: {
    page: number
    pageSize: number
    userId?: string
    label?: ActivityLabel
    date?: string
  }): Promise<AdminActivityResponse>
  adminActivityThumbnail(activityId: string): Promise<string>
  startTracking(
    mode: TrackingMode,
  ): Promise<{ sessionId: string; startedAt: string; label: ActivityLabel }>
  stopTracking(): Promise<void>
  onTrackingEvent(callback: (event: TrackingEvent) => void): () => void
}
