import { useEffect, useState } from 'react'
import { AuthScreen } from './components/AuthScreen'
import { AdminDashboard } from './components/AdminDashboard'
import { AdminOverview } from './components/AdminOverview'
import { Dashboard } from './components/Dashboard'
import { ScreenshotHistory } from './components/ScreenshotHistory'
import { SettingsPage } from './components/SettingsPage'
import type { ActivityLabel, AppView, TrackingEvent, TrackingMode, User } from './types'

const navigation: Array<{ view: AppView; label: string; icon: string }> = [
  { view: 'overview', label: 'Overview', icon: '◫' },
  { view: 'screenshots', label: 'Screenshots', icon: '▧' },
  { view: 'settings', label: 'Settings', icon: '⚙' },
]
const adminNavigation = [
  { view: 'admin-overview' as const, label: 'Admin dashboard', icon: '▤' },
  { view: 'admin' as const, label: 'Activity review', icon: '◎' },
]

function readDailyGoal(): number {
  const stored = Number(localStorage.getItem('daily-focus-goal') ?? 8)
  if (!Number.isFinite(stored) || stored < 1 || stored > 16 || !Number.isInteger(stored * 2)) {
    return 8
  }
  return stored
}

function App() {
  const [user, setUser] = useState<User | null>(null)
  const [loadedProfilePicture, setLoadedProfilePicture] = useState<{
    userId: string
    url: string
    image: string | null
  } | null>(null)
  const [view, setView] = useState<AppView>('overview')
  const [dailyTargetHours, setDailyTargetHours] = useState(readDailyGoal)
  const [activeCategory, setActiveCategory] = useState<ActivityLabel | null>(null)
  const [activeMode, setActiveMode] = useState<TrackingMode | null>(null)
  const [captureVersion, setCaptureVersion] = useState(0)
  const [lastCapture, setLastCapture] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [startupError, setStartupError] = useState<string | null>(null)
  const [restoring, setRestoring] = useState(true)

  useEffect(() => {
    let mounted = true
    void window.screenTracker
      .restoreSession()
      .then((restoredUser) => {
        if (mounted) setUser(restoredUser)
      })
      .catch((error: unknown) => {
        if (mounted) setStartupError(error instanceof Error ? error.message : 'Could not restore sign-in.')
      })
      .finally(() => {
        if (mounted) setRestoring(false)
      })
    return () => {
      // Ignore a late IPC result after this component has unmounted.
      mounted = false
    }
  }, [])

  useEffect(() => {
    let mounted = true
    const pictureUrl = user?.profile_picture_url
    if (
      !user ||
      !pictureUrl ||
      (loadedProfilePicture?.userId === user.id && loadedProfilePicture.url === pictureUrl)
    ) return
    void window.screenTracker
      .profilePicture(user.id)
      .then((picture) => {
        if (mounted) {
          setLoadedProfilePicture({ userId: user.id, url: pictureUrl, image: picture })
        }
      })
      .catch(() => {
        if (mounted) {
          setLoadedProfilePicture({ userId: user.id, url: pictureUrl, image: null })
        }
      })
    return () => {
      mounted = false
    }
  }, [loadedProfilePicture, user])

  useEffect(() => {
    const removeListener = window.screenTracker.onTrackingEvent((event: TrackingEvent) => {
      if (event.type === 'capture') {
        setActiveCategory(event.label)
        setCaptureVersion((value) => value + 1)
        setLastCapture(event.capturedAt)
        setNotice(`Screenshot captured and labeled ${event.label}.`)
      } else if (event.type === 'error') {
        setActiveCategory(null)
        setActiveMode(null)
        setNotice(event.message)
      } else {
        setActiveCategory(null)
        setActiveMode(null)
      }
    })
    return removeListener
  }, [])

  async function startTracking(mode: TrackingMode) {
    setNotice(
      mode === 'auto'
        ? 'Starting AI classification and uploading the first screenshot…'
        : 'Starting focus session and uploading the first screenshot…',
    )
    try {
      const session = await window.screenTracker.startTracking(mode)
      setActiveCategory(session.label)
      setActiveMode(mode)
      setNotice('Focus session started.')
    } catch (error) {
      setActiveCategory(null)
      setActiveMode(null)
      setNotice(error instanceof Error ? error.message : 'Could not start tracking.')
    }
  }

  async function stopTracking() {
    try {
      await window.screenTracker.stopTracking()
      setActiveCategory(null)
      setActiveMode(null)
      setNotice('Focus session ended.')
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not end the focus session.')
    }
  }

  async function logout() {
    try {
      await window.screenTracker.logout()
      setUser(null)
      setLoadedProfilePicture(null)
      setActiveCategory(null)
      setActiveMode(null)
      setView('overview')
      setNotice(null)
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Could not sign out.')
    }
  }

  function saveDailyGoal(hours: number) {
    localStorage.setItem('daily-focus-goal', String(hours))
    setDailyTargetHours(hours)
    setNotice('Daily focus goal saved.')
  }

  function updateProfile(updatedUser: User, picture: string | null) {
    setUser(updatedUser)
    setLoadedProfilePicture(
      updatedUser.profile_picture_url
        ? { userId: updatedUser.id, url: updatedUser.profile_picture_url, image: picture }
        : null,
    )
    setNotice('Profile settings saved.')
  }

  const profilePicture =
    user?.profile_picture_url &&
    loadedProfilePicture?.userId === user.id &&
    loadedProfilePicture.url === user.profile_picture_url
      ? loadedProfilePicture.image
      : null

  const visibleNavigation = user?.role === 'admin'
    ? [...navigation, ...adminNavigation]
    : navigation

  if (restoring) {
    return <main className="loading-screen"><span className="spinner" />Restoring your session…</main>
  }
  if (!user) {
    return <AuthScreen onAuthenticated={setUser} startupError={startupError} />
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <span className="brand-mark small-mark">ST</span>
          <div>
            <strong>Screen Tracker</strong>
            <span>Focus workspace</span>
          </div>
        </div>
        <div className="nav-caption">WORKSPACE</div>
        <nav aria-label="Main navigation">
          {visibleNavigation.map((item) => (
            <button
              aria-current={view === item.view ? 'page' : undefined}
              className={`nav-item ${view === item.view ? 'selected' : ''}`}
              key={item.view}
              onClick={() => setView(item.view)}
              type="button"
            >
              <span className="nav-icon">{item.icon}</span>
              {item.label}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <span className={`connection-dot ${activeCategory ? 'connected' : ''}`} />
          <span>{activeCategory ? 'Tracking is active' : 'Tracking is paused'}</span>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb">Workspace <span>/</span> {visibleNavigation.find((item) => item.view === view)?.label}</div>
          <div className="account-menu">
            <div className="avatar">
              {profilePicture
                ? <img alt="" src={profilePicture} />
                : user.name.slice(0, 1).toUpperCase()}
            </div>
            <div className="account-label">
              <strong>{user.name}</strong>
              <span>{user.email}</span>
            </div>
            <button className="text-button logout-button" onClick={() => void logout()} type="button">
              Sign out
            </button>
          </div>
        </header>

        {view === 'overview' && (
          <Dashboard
            activeCategory={activeCategory}
            activeMode={activeMode}
            captureVersion={captureVersion}
            dailyTargetHours={dailyTargetHours}
            lastCapture={lastCapture}
            notice={notice}
            onStart={startTracking}
            onStop={stopTracking}
          />
        )}
        {view === 'screenshots' && <ScreenshotHistory />}
        {view === 'settings' && (
          <SettingsPage
            dailyTargetHours={dailyTargetHours}
            onProfileUpdated={updateProfile}
            onSaveGoal={saveDailyGoal}
            profilePicture={profilePicture}
            user={user}
          />
        )}
        {view === 'admin' && user.role === 'admin' && <AdminDashboard />}
        {view === 'admin-overview' && user.role === 'admin' && (
          <AdminOverview currentUserId={user.id} />
        )}
      </main>
    </div>
  )
}

export default App
