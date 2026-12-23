import { useEffect, useState } from 'react'
import type { ActivityLabel, ScreenshotHistoryItem } from '../types'

const categories: Array<{ value: ActivityLabel | ''; label: string }> = [
  { value: '', label: 'All categories' },
  { value: 'productive', label: 'Productive' },
  { value: 'media', label: 'Media' },
  { value: 'gaming', label: 'Gaming' },
]

export function ScreenshotHistory() {
  const [category, setCategory] = useState<ActivityLabel | ''>('')
  const [dateInput, setDateInput] = useState('')
  const [appliedDate, setAppliedDate] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize] = useState(12)
  const [total, setTotal] = useState(0)
  const [items, setItems] = useState<ScreenshotHistoryItem[]>([])
  const [loadedRequest, setLoadedRequest] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [reload, setReload] = useState(0)
  const requestKey = [appliedDate, category, page, pageSize, reload].join('|')
  const loading = loadedRequest !== requestKey

  useEffect(() => {
    let cancelled = false
    void window.screenTracker
      .screenshotHistory({
        page,
        pageSize,
        ...(category ? { label: category } : {}),
        ...(appliedDate ? { date: appliedDate } : {}),
      })
      .then(async (response) => {
        // Load previews concurrently; a missing thumbnail should not hide the history row.
        const previews = await Promise.all(
          response.items.map(async (item) => {
            try {
              return await window.screenTracker.screenshotThumbnail(item.id)
            } catch {
              return undefined
            }
          }),
        )
        if (cancelled) return
        setItems(response.items.map((item, index) => ({ ...item, preview: previews[index] })))
        setTotal(response.total)
        setError(null)
        setLoadedRequest(requestKey)
      })
      .catch((reason: unknown) => {
        if (!cancelled) {
          setError(reason instanceof Error ? reason.message : 'Could not load screenshots.')
          setLoadedRequest(requestKey)
        }
      })
    return () => {
      cancelled = true
    }
  }, [appliedDate, category, page, pageSize, reload, requestKey])

  function applyDate() {
    if (dateInput && !/^\d{4}-\d{2}-\d{2}$/.test(dateInput)) {
      setError('Enter the date as YYYY-MM-DD.')
      return
    }
    setPage(1)
    setAppliedDate(dateInput)
    setReload((value) => value + 1)
  }

  return (
    <div className="page-content">
      <div className="page-heading">
        <div>
          <p className="eyebrow">YOUR CAPTURES</p>
          <h1>Screenshot history</h1>
          <p className="muted">Private to your account. Filter by activity category or UTC date.</p>
        </div>
        <span className="date-chip">{total} screenshot{total === 1 ? '' : 's'}</span>
      </div>

      <section className="panel history-panel">
        <div className="history-filters">
          <label>
            Category
            <select
              onChange={(event) => {
                setPage(1)
                setCategory(event.target.value as ActivityLabel | '')
              }}
              value={category}
            >
              {categories.map((option) => (
                <option key={option.value || 'all'} value={option.value}>{option.label}</option>
              ))}
            </select>
          </label>
          <label>
            UTC date
            <input
              onChange={(event) => setDateInput(event.target.value)}
              placeholder="YYYY-MM-DD"
              type="date"
              value={dateInput}
            />
          </label>
          <button className="button secondary filter-button" onClick={applyDate} type="button">
            Apply date
          </button>
          {(category || appliedDate) && (
            <button
              className="text-button clear-filter"
              onClick={() => {
                setCategory('')
                setDateInput('')
                setAppliedDate('')
                setPage(1)
              }}
              type="button"
            >
              Clear filters
            </button>
          )}
        </div>

        {!loading && error && <div className="alert error" role="alert">{error}</div>}
        {loading ? (
          <div className="empty-state">Loading screenshot history…</div>
        ) : items.length === 0 ? (
          <div className="empty-state">
            <span className="empty-icon">▧</span>
            <h2>No screenshots found</h2>
            <p className="muted">Start a focus session to capture screenshots every 10 seconds.</p>
          </div>
        ) : (
          <div className="screenshot-grid">
            {items.map((item) => (
              <article className="screenshot-card" key={item.id}>
                {item.preview ? (
                  <img alt={`${item.label} screenshot`} className="screenshot-preview" src={item.preview} />
                ) : (
                  <div className="screenshot-placeholder">Preview unavailable</div>
                )}
                <div className="screenshot-card-info">
                  <span className={`category-tag ${item.label}`}>{titleCase(item.label)}</span>
                  <time dateTime={item.captured_at}>{formatTime(item.captured_at)}</time>
                  <span className="muted small">
                    {Math.round(item.confidence * 100)}% confidence · {formatSize(item.file_size)}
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
          <span>Page {page} of {Math.max(1, Math.ceil(total / pageSize))}</span>
          <button
            className="button secondary"
            disabled={loading || page * pageSize >= total}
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
