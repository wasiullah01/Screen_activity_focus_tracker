import { useEffect, useState } from 'react'
import type { ActivityLabel, DailyAnalytics, TrackingMode } from '../types'
import { formatDuration } from '../utils/time'

interface DashboardProps {
  activeCategory: ActivityLabel | null
  activeMode: TrackingMode | null
  captureVersion: number
  dailyTargetHours: number
  lastCapture: string | null
  notice: string | null
  onStart: (mode: TrackingMode) => Promise<void>
  onStop: () => Promise<void>
}

const categories: Array<{ id: ActivityLabel; title: string; color: string }> = [
  { id: 'productive', title: 'Productive', color: 'cyan' },
  { id: 'media', title: 'Media', color: 'blue' },
  { id: 'gaming', title: 'Gaming', color: 'mint' },
]

const emptyStats: DailyAnalytics = {
  date: new Date().toISOString().slice(0, 10),
  productive_sec: 0,
  media_sec: 0,
  gaming_sec: 0,
}

export function Dashboard({
  activeCategory,
  activeMode,
  captureVersion,
  dailyTargetHours,
  lastCapture,
  notice,
  onStart,
  onStop,
}: DashboardProps) {
  const [stats, setStats] = useState<DailyAnalytics>(emptyStats)
  const [selectedMode, setSelectedMode] = useState<TrackingMode>('auto')
  const [consentOpen, setConsentOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    const day = new Date().toISOString().slice(0, 10)
    void window.screenTracker
      .dailyAnalytics(day)
      .then((result) => {
        if (!cancelled) {
          setStats(result)
          setLoadError(null)
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setLoadError(error instanceof Error ? error.message : 'Could not load today’s summary.')
        }
      })
    return () => {
      // A newer capture can trigger a replacement request; discard this stale response.
      cancelled = true
    }
  }, [captureVersion])

  const total = stats.productive_sec + stats.media_sec + stats.gaming_sec
  const targetSeconds = dailyTargetHours * 3600
  const goalPercent = targetSeconds ? Math.min(100, Math.round((stats.productive_sec / targetSeconds) * 100)) : 0

  async function start() {
    setBusy(true)
    setConsentOpen(false)
    try {
      await onStart(selectedMode)
    } finally {
      setBusy(false)
    }
  }

  async function stop() {
    setBusy(true)
    await onStop()
    setBusy(false)
  }

  return (
    <div className="page-content">
      <div className="page-heading">
        <div>
          <p className="eyebrow">OVERVIEW</p>
          <h1>Today at a glance</h1>
          <p className="muted">Your focus time, activity mix, and current session.</p>
        </div>
        <span className="date-chip">{formatDate(stats.date)}</span>
      </div>

      {(notice || loadError) && (
        <div className={`alert ${loadError || notice?.startsWith('Tracking stopped') ? 'error' : ''}`} role="status">
          {loadError ?? notice}
        </div>
      )}

      <section className="metric-grid">
        <MetricCard
          caption="Across all tracked categories"
          label="Total tracked"
          value={formatDuration(total)}
        />
        <MetricCard
          caption={`of your ${dailyTargetHours} hour goal`}
          label="Productive time"
          value={formatDuration(stats.productive_sec)}
          color="cyan"
        />
        <MetricCard
          caption="Productive time toward your goal"
          label="Daily goal"
          value={`${goalPercent}%`}
          color="violet"
        />
      </section>

      <section className="content-grid">
        <article className="panel">
          <div className="panel-heading">
            <div>
              <h2>Activity breakdown</h2>
              <p className="muted">Time is grouped by the AI prediction or category you choose.</p>
            </div>
          </div>
          <div className="activity-list">
            {categories.map((category) => {
              const seconds = stats[`${category.id}_sec`]
              const share = total ? (seconds / total) * 100 : 0
              return (
                <div className="activity-row" key={category.id}>
                  <div className="activity-row-heading">
                    <span className={`dot ${category.color}`} />
                    <span>{category.title}</span>
                    <strong>{formatDuration(seconds)}</strong>
                  </div>
                  <div className="progress-track">
                    <div className={`progress-fill ${category.color}`} style={{ width: `${share}%` }} />
                  </div>
                </div>
              )
            })}
          </div>
        </article>

        <article className="panel session-panel">
          <div className="panel-heading">
            <div>
              <h2>{activeCategory ? 'Focus session active' : 'Start a focus session'}</h2>
              <p className="muted">
                {activeCategory
                  ? activeMode === 'auto'
                    ? `AI is classifying screenshots automatically. Current prediction: ${titleCase(activeCategory)}.`
                    : `Capturing ${titleCase(activeCategory)} screenshots every 10 seconds.`
                  : 'Start automatic AI classification or choose a category manually.'}
              </p>
            </div>
            <span className={`status-pill ${activeCategory ? 'live' : ''}`}>
              <span className="dot" />
              {activeCategory ? 'LIVE' : 'PAUSED'}
            </span>
          </div>
          <label className="category-select-label">
            Classification mode
            <select
              disabled={Boolean(activeCategory) || busy}
              onChange={(event) => setSelectedMode(event.target.value as TrackingMode)}
              value={selectedMode}
            >
              <option value="auto">Automatic (AI model)</option>
              {categories.map((category) => (
                <option key={category.id} value={category.id}>{category.title}</option>
              ))}
            </select>
          </label>
          {activeCategory ? (
            <button className="button danger wide" disabled={busy} onClick={() => void stop()} type="button">
              {busy ? 'Stopping…' : 'End focus session'}
            </button>
          ) : (
            <button className="button primary wide" disabled={busy} onClick={() => setConsentOpen(true)} type="button">
              {busy ? 'Starting…' : 'Start focus'}
            </button>
          )}
          <p className="privacy-note">
            A screenshot is taken immediately, then every 10 seconds while the session is active.
          </p>
          {lastCapture && (
            <p className="last-capture">Last capture: {new Date(lastCapture).toLocaleTimeString()}</p>
          )}
        </article>
      </section>

      {consentOpen && (
        <div className="modal-backdrop" role="presentation">
          <section aria-labelledby="consent-title" aria-modal="true" className="dialog" role="dialog">
            <p className="eyebrow">BEFORE YOU START</p>
            <h2 id="consent-title">Allow screen tracking?</h2>
            {selectedMode === 'auto' ? (
              <p>
                Screen Activity Tracker will capture the full screen every 10 seconds, classify the
                foreground app window with your local AI model, and upload the prediction with the
                full-screen screenshot to your account. Tracking continues only while this session is
                active; you can end it at any time.
              </p>
            ) : (
              <p>
                Screen Activity Tracker will capture and upload a screenshot now and every 10 seconds,
                labeled <strong>{titleCase(selectedMode)}</strong>. Tracking continues only while
                this focus session is active. You can end it at any time.
              </p>
            )}
            <div className="dialog-actions">
              <button className="button secondary" onClick={() => setConsentOpen(false)} type="button">
                Cancel
              </button>
              <button className="button primary" onClick={() => void start()} type="button">
                I agree, start
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  )
}

function MetricCard({
  label,
  value,
  caption,
  color = '',
}: {
  label: string
  value: string
  caption: string
  color?: string
}) {
  return (
    <article className="metric-card">
      <p className="muted">{label}</p>
      <strong className={color}>{value}</strong>
      <span>{caption}</span>
    </article>
  )
}

function formatDate(date: string): string {
  return new Date(`${date}T12:00:00`).toLocaleDateString(undefined, {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
  })
}

function titleCase(value: string): string {
  return value.charAt(0).toUpperCase() + value.slice(1)
}
