import { useEffect, useState } from 'react'
import type {
  ActivityLabel,
  AdminOverview as AdminOverviewData,
  AdminSession,
  User,
} from '../types'
import { formatDuration } from '../utils/time'

const categories: Array<{ id: ActivityLabel; title: string; color: string }> = [
  { id: 'productive', title: 'Productive', color: 'cyan' },
  { id: 'media', title: 'Media', color: 'blue' },
  { id: 'gaming', title: 'Gaming', color: 'mint' },
]

interface AdminOverviewProps {
  currentUserId: string
}

export function AdminOverview({ currentUserId }: AdminOverviewProps) {
  const [date, setDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [search, setSearch] = useState('')
  const [categoryFilter, setCategoryFilter] = useState<ActivityLabel | ''>('')
  const [activeSessionsOnly, setActiveSessionsOnly] = useState(false)
  const [overview, setOverview] = useState<AdminOverviewData | null>(null)
  const [users, setUsers] = useState<User[]>([])
  const [sessions, setSessions] = useState<AdminSession[]>([])
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [pendingUserId, setPendingUserId] = useState<string | null>(null)
  const [exporting, setExporting] = useState(false)
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let active = true
    void Promise.all([
      window.screenTracker.adminOverview(date),
      window.screenTracker.adminUsers({
        page: 1,
        pageSize: 100,
        ...(search.trim() ? { search: search.trim() } : {}),
      }),
      window.screenTracker.adminSessions({
        page: 1,
        pageSize: 25,
        activeOnly: activeSessionsOnly,
      }),
    ])
      .then(([overviewResult, userResult, sessionResult]) => {
        if (!active) return
        setOverview(overviewResult)
        setUsers(userResult.items)
        setSessions(sessionResult.items)
        setError(null)
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(reason instanceof Error ? reason.message : 'Could not load admin dashboard.')
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [activeSessionsOnly, date, reload, search])

  async function updateUser(userId: string, update: { role?: 'user' | 'admin'; is_active?: boolean }) {
    setPendingUserId(userId)
    setLoading(true)
    setNotice(null)
    setError(null)
    try {
      const updatedUser = await window.screenTracker.updateAdminUser(userId, update)
      setUsers((current) => current.map((user) => user.id === userId ? updatedUser : user))
      setReload((value) => value + 1)
      setNotice(`Updated ${updatedUser.name}'s account.`)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not update this account.')
    } finally {
      setPendingUserId(null)
    }
  }

  async function exportReport() {
    setExporting(true)
    setError(null)
    try {
      const csv = await window.screenTracker.exportAdminActivities({
        date: date || undefined,
        label: categoryFilter || undefined,
      })
      const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
      const link = document.createElement('a')
      link.href = url
      link.download = `activity-report-${date || 'all-dates'}.csv`
      document.body.append(link)
      link.click()
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      setNotice('CSV report downloaded.')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not export the report.')
    } finally {
      setExporting(false)
    }
  }

  const maxSeconds = overview
    ? Math.max(...categories.map(({ id }) => overview.category_seconds[id]), 1)
    : 1

  return (
    <div className="page-content admin-overview-page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">ADMINISTRATION</p>
          <h1>Admin dashboard</h1>
          <p className="muted">Account health, tracking sessions, and prediction confidence.</p>
        </div>
        <label className="admin-date-filter">
          Report date (UTC)
          <input
            type="date"
            value={date}
            onChange={(event) => {
              setLoading(true)
              setDate(event.target.value)
            }}
          />
        </label>
      </div>

      {error && <div className="alert error" role="alert">{error}</div>}
      {notice && <div className="alert" role="status">{notice}</div>}
      {loading && !overview ? (
        <div className="empty-state">Loading admin dashboard…</div>
      ) : overview ? (
        <>
          <section className="admin-metric-grid">
            <Metric label="Registered accounts" value={overview.user_count} detail="All accounts" />
            <Metric
              label="Active accounts"
              value={overview.active_user_count}
              detail={`${overview.inactive_user_count} disabled`}
            />
            <Metric
              label="Active sessions"
              value={overview.active_session_count}
              detail={`${overview.session_count} started on selected date`}
            />
            <Metric
              label="Activity samples"
              value={overview.activity_count}
              detail={`Average confidence: ${formatPercent(overview.average_confidence)}`}
            />
          </section>

          <div className="admin-overview-grid">
            <section className="panel">
              <div className="panel-heading">
                <div>
                  <h2>Category breakdown</h2>
                  <p className="muted">Estimated tracked time and samples for {overview.date} UTC.</p>
                </div>
              </div>
              <div className="activity-list">
                {categories.map((category) => {
                  const seconds = overview.category_seconds[category.id]
                  const share = (seconds / maxSeconds) * 100
                  return (
                    <div className="activity-row" key={category.id}>
                      <div className="activity-row-heading">
                        <span className={`dot ${category.color}`} />
                        <span>{category.title}</span>
                        <strong>{formatDuration(seconds)}</strong>
                      </div>
                      <div className="progress-track">
                        <div
                          className={`progress-fill ${category.color}`}
                          style={{ width: `${share}%` }}
                        />
                      </div>
                      <p className="admin-chart-detail">
                        {overview.category_counts[category.id]} samples · confidence{' '}
                        {formatPercent(overview.average_confidence_by_label[category.id])}
                      </p>
                    </div>
                  )
                })}
              </div>
              <p className="admin-disclaimer">
                Confidence is the model’s estimate, not a measured accuracy score. No reviewed labels
                are currently collected.
              </p>
            </section>

            <section className="panel">
              <div className="panel-heading">
                <div>
                  <h2>Recent tracking sessions</h2>
                  <p className="muted">
                    {activeSessionsOnly ? 'Active sessions' : 'Latest 25 sessions across all accounts'}.
                  </p>
                </div>
                <button
                  className="button secondary"
                  onClick={() => setActiveSessionsOnly((value) => !value)}
                  type="button"
                >
                  {activeSessionsOnly ? 'Show recent history' : 'Show active only'}
                </button>
              </div>
              {sessions.length === 0 ? (
                <p className="empty-state">No tracking sessions found.</p>
              ) : (
                <div className="admin-session-list">
                  {sessions.map((session) => (
                    <article className="admin-session-row" key={session.id}>
                      <div>
                        <strong>{session.user_name}</strong>
                        <span>{session.user_email}</span>
                        <small>{session.device_name || 'Unknown device'} · {session.activity_count} samples</small>
                      </div>
                      <div className="admin-session-state">
                        <span className={`status-pill ${session.ended_at ? '' : 'live'}`}>
                          {session.ended_at ? 'ENDED' : 'ACTIVE'}
                        </span>
                        <time dateTime={session.started_at}>{formatDateTime(session.started_at)}</time>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
          </div>

          <section className="panel admin-users-panel">
            <div className="panel-heading">
              <div>
                <h2>User management</h2>
                <p className="muted">Promote or demote roles and enable or disable accounts.</p>
              </div>
              <input
                aria-label="Search users"
                className="admin-user-search"
                onChange={(event) => {
                  setLoading(true)
                  setSearch(event.target.value)
                }}
                placeholder="Search name or email"
                value={search}
              />
            </div>
            {users.length === 0 ? (
              <p className="empty-state">No users match this search.</p>
            ) : (
              <div className="admin-user-list">
                {users.map((user) => {
                  const pending = pendingUserId === user.id
                  const isCurrentAdmin = user.id === currentUserId
                  return (
                    <article className="admin-user-row" key={user.id}>
                      <div className="admin-user-identity">
                        <strong>{user.name}{isCurrentAdmin ? ' (you)' : ''}</strong>
                        <span>{user.email}</span>
                      </div>
                      <label>
                        Role
                        <select
                          disabled={pending || isCurrentAdmin}
                          onChange={(event) => {
                            void updateUser(user.id, { role: event.target.value as User['role'] })
                          }}
                          value={user.role}
                        >
                          <option value="user">User</option>
                          <option value="admin">Admin</option>
                        </select>
                      </label>
                      <span className={`status-pill ${user.is_active ? 'live' : ''}`}>
                        {user.is_active ? 'ACTIVE' : 'DISABLED'}
                      </span>
                      <button
                        className={`button ${user.is_active ? 'secondary' : 'primary'}`}
                        disabled={pending || isCurrentAdmin}
                        onClick={() => void updateUser(user.id, { is_active: !user.is_active })}
                        type="button"
                      >
                        {pending ? 'Saving…' : user.is_active ? 'Disable' : 'Enable'}
                      </button>
                    </article>
                  )
                })}
              </div>
            )}
            <p className="admin-disclaimer">
              This view lists up to 100 matching accounts. At least one active admin must remain.
            </p>
          </section>

          <section className="panel admin-export-panel">
            <div>
              <h2>Export activity report</h2>
              <p className="muted">Download activity records for the selected UTC date as CSV.</p>
            </div>
            <label>
              Category
              <select
                onChange={(event) => setCategoryFilter(event.target.value as ActivityLabel | '')}
                value={categoryFilter}
              >
                <option value="">All categories</option>
                {categories.map((category) => (
                  <option key={category.id} value={category.id}>{category.title}</option>
                ))}
              </select>
            </label>
            <button className="button primary" disabled={exporting} onClick={() => void exportReport()} type="button">
              {exporting ? 'Preparing…' : 'Download CSV'}
            </button>
          </section>
        </>
      ) : null}
    </div>
  )
}

function Metric({ label, value, detail }: { label: string; value: number; detail: string }) {
  return (
    <article className="metric-card">
      <p className="muted">{label}</p>
      <strong>{value.toLocaleString()}</strong>
      <span>{detail}</span>
    </article>
  )
}

function formatPercent(value: number | null): string {
  return value === null ? '—' : `${Math.round(value * 100)}%`
}

function formatDateTime(value: string): string {
  return new Date(value).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}
