import { useEffect, useState } from 'react'
import type { ActivityLabel, AdminActivity, User } from '../types'

const categories: Array<{ value: ActivityLabel | ''; label: string }> = [
  { value: '', label: 'All categories' },
  { value: 'productive', label: 'Productive' },
  { value: 'media', label: 'Media' },
  { value: 'gaming', label: 'Gaming' },
]

export function AdminDashboard() {
  const [users, setUsers] = useState<User[]>([])
  const [userCount, setUserCount] = useState(0)
  const [activities, setActivities] = useState<AdminActivity[]>([])
  const [activityCount, setActivityCount] = useState(0)
  const [search, setSearch] = useState('')
  const [userId, setUserId] = useState('')
  const [date, setDate] = useState('')
  const [label, setLabel] = useState<ActivityLabel | ''>('')
  const [page, setPage] = useState(1)
  const [loadedRequest, setLoadedRequest] = useState('')
  const [error, setError] = useState<string | null>(null)
  const pageSize = 20
  const requestKey = [date, label, page, search, userId].join('|')
  const loading = loadedRequest !== requestKey

  useEffect(() => {
    let active = true
    void Promise.all([
      window.screenTracker.adminUsers({
        page: 1,
        pageSize: 100,
        ...(search.trim() ? { search: search.trim() } : {}),
      }),
      window.screenTracker.adminActivities({
        page,
        pageSize,
        ...(userId ? { userId } : {}),
        ...(label ? { label } : {}),
        ...(date ? { date } : {}),
      }),
    ])
      .then(async ([userResponse, activityResponse]) => {
        // Previews are optional; keep the activity list usable if one image fails to load.
        const rows = await Promise.all(
          activityResponse.items.map(async (activity) => {
            if (!activity.screenshot_id) return activity
            try {
              return {
                ...activity,
                preview: await window.screenTracker.adminActivityThumbnail(activity.id),
              }
            } catch (reason) {
              return {
                ...activity,
                previewError: reason instanceof Error ? reason.message : 'Screenshot preview unavailable.',
              }
            }
          }),
        )
        if (!active) return
        setUsers(userResponse.items)
        setUserCount(userResponse.total)
        setActivities(rows)
        setActivityCount(activityResponse.total)
        setError(null)
        setLoadedRequest(requestKey)
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(reason instanceof Error ? reason.message : 'Could not load admin activity.')
          setLoadedRequest(requestKey)
        }
      })

    return () => {
      active = false
    }
  }, [date, label, page, requestKey, search, userId])

  return (
    <div className="page-content">
      <div className="page-heading">
        <div>
          <p className="eyebrow">ADMINISTRATION</p>
          <h1>Team activity</h1>
          <p className="muted">Review registered users and their activity captures.</p>
        </div>
        <span className="date-chip">{userCount} user{userCount === 1 ? '' : 's'}</span>
      </div>

      <section className="panel admin-panel">
        <div className="admin-heading">
          <div>
            <h2>Activity records</h2>
            <p className="muted">{activityCount} matching record{activityCount === 1 ? '' : 's'}</p>
          </div>
        </div>
        <div className="admin-filters">
          <label>
            Find users
            <input
              onChange={(event) => {
                setSearch(event.target.value)
                setPage(1)
              }}
              placeholder="Name or email"
              value={search}
            />
          </label>
          <label>
            User
            <select
              onChange={(event) => {
                setUserId(event.target.value)
                setPage(1)
              }}
              value={userId}
            >
              <option value="">All users</option>
              {users.map((user) => (
                <option key={user.id} value={user.id}>{user.name} · {user.email}</option>
              ))}
            </select>
          </label>
          <label>
            Category
            <select
              onChange={(event) => {
                setLabel(event.target.value as ActivityLabel | '')
                setPage(1)
              }}
              value={label}
            >
              {categories.map((option) => (
                <option key={option.value || 'all'} value={option.value}>{option.label}</option>
              ))}
            </select>
          </label>
          <label>
            UTC date
            <input onChange={(event) => { setDate(event.target.value); setPage(1) }} type="date" value={date} />
          </label>
        </div>
        {!loading && error && <div className="alert error" role="alert">{error}</div>}

        {loading ? (
          <div className="empty-state">Loading team activity…</div>
        ) : activities.length === 0 ? (
          <div className="empty-state">
            <span className="empty-icon">◎</span>
            <h2>No activity found</h2>
            <p className="muted">Try changing the filters or check again when users have tracked activity.</p>
          </div>
        ) : (
          <div className="admin-activity-list">
            {activities.map((activity) => (
              <article className="admin-activity-row" key={activity.id}>
                {activity.preview ? (
                  <img
                    alt={`${activity.user_name}'s ${activity.label} screenshot`}
                    className="admin-preview"
                    src={activity.preview}
                  />
                ) : (
                  <div className="admin-preview admin-preview-empty">
                    {activity.screenshot_id ? activity.previewError || 'Preview unavailable' : 'No screenshot'}
                  </div>
                )}
                <div className="admin-activity-details">
                  <div className="admin-user-line">
                    <strong>{activity.user_name}</strong>
                    <span>{activity.user_email}</span>
                  </div>
                  <span className={`category-tag ${activity.label}`}>{titleCase(activity.label)}</span>
                  <time dateTime={activity.captured_at}>{formatTime(activity.captured_at)}</time>
                  <span className="muted small">
                    {Math.round(activity.confidence * 100)}% confidence
                    {activity.file_size !== null && ` · ${formatSize(activity.file_size)}`}
                  </span>
                </div>
              </article>
            ))}
          </div>
        )}

        <div className="pagination">
          <button
            className="button secondary"
            disabled={page <= 1 || loading}
            onClick={() => setPage((value) => value - 1)}
            type="button"
          >
            Previous
          </button>
          <span>Page {page} of {Math.max(1, Math.ceil(activityCount / pageSize))}</span>
          <button
            className="button secondary"
            disabled={loading || page * pageSize >= activityCount}
            onClick={() => setPage((value) => value + 1)}
            type="button"
          >
            Next
          </button>
        </div>
      </section>
    </div>
  )
}

function titleCase(value: string): string {
  return value.charAt(0).toUpperCase() + value.slice(1)
}

function formatTime(value: string): string {
  return new Date(value).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}

function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}
