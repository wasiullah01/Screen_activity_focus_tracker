import { useState, type FormEvent } from 'react'
import type { User } from '../types'

interface AuthScreenProps {
  onAuthenticated: (user: User) => void
  startupError: string | null
}

export function AuthScreen({ onAuthenticated, startupError }: AuthScreenProps) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(startupError)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const user =
        mode === 'register'
          ? await window.screenTracker.register({ name: name.trim(), email: email.trim(), password })
          : await window.screenTracker.login({ email: email.trim(), password })
      onAuthenticated(user)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not sign in.')
    } finally {
      setBusy(false)
    }
  }

  function switchMode() {
    setMode((current) => (current === 'login' ? 'register' : 'login'))
    setError(null)
  }

  return (
    <main className="auth-screen">
      <section className="auth-card">
        <div className="brand-mark">ST</div>
        <p className="eyebrow">SCREEN ACTIVITY TRACKER</p>
        <h1>{mode === 'login' ? 'Welcome back' : 'Create your account'}</h1>
        <p className="muted">
          {mode === 'login'
            ? 'Sign in to review your focus time and screenshots.'
            : 'Set up an account to start tracking your focus.'}
        </p>
        {error && <div className="alert error" role="alert">{error}</div>}
        <form onSubmit={(event) => void submit(event)} className="form-stack">
          {mode === 'register' && (
            <label>
              Your name
              <input
                autoComplete="name"
                maxLength={120}
                onChange={(event) => setName(event.target.value)}
                required
                value={name}
              />
            </label>
          )}
          <label>
            Email
            <input
              autoComplete="email"
              maxLength={254}
              onChange={(event) => setEmail(event.target.value)}
              required
              type="email"
              value={email}
            />
          </label>
          <label>
            Password{mode === 'register' ? ' (at least 8 characters)' : ''}
            <input
              autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
              maxLength={128}
              minLength={mode === 'register' ? 8 : undefined}
              onChange={(event) => setPassword(event.target.value)}
              required
              type="password"
              value={password}
            />
          </label>
          <button className="button primary wide" disabled={busy} type="submit">
            {busy
              ? mode === 'register'
                ? 'Creating account…'
                : 'Signing in…'
              : mode === 'register'
                ? 'Create account'
                : 'Sign in'}
          </button>
        </form>
        <button className="text-button mode-switch" onClick={switchMode} type="button">
          {mode === 'login' ? 'New here? Create an account' : 'Already registered? Sign in'}
        </button>
        <p className="auth-footnote">Your screen is captured only during an active focus session.</p>
      </section>
    </main>
  )
}
