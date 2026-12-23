import { useState } from 'react'
import type { User } from '../types'

interface SettingsPageProps {
  user: User
  profilePicture: string | null
  dailyTargetHours: number
  onSaveGoal: (hours: number) => void
  onProfileUpdated: (user: User, picture: string | null) => void
}

export function SettingsPage({
  user,
  profilePicture,
  dailyTargetHours,
  onSaveGoal,
  onProfileUpdated,
}: SettingsPageProps) {
  const [goal, setGoal] = useState(String(dailyTargetHours))
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState(false)
  const [profileMessage, setProfileMessage] = useState<string | null>(null)
  const [profileError, setProfileError] = useState(false)
  const [updatingProfile, setUpdatingProfile] = useState(false)

  function saveGoal() {
    const hours = Number(goal)
    if (!Number.isFinite(hours) || hours < 1 || hours > 16 || !Number.isInteger(hours * 2)) {
      setError(true)
      setMessage('Choose between 1 and 16 hours in half-hour steps.')
      return
    }
    onSaveGoal(hours)
    setError(false)
    setMessage('Daily goal saved.')
  }

  async function uploadPicture(file: File | undefined) {
    if (!file) return
    setUpdatingProfile(true)
    setProfileMessage(null)
    try {
      const image = new Uint8Array(await file.arrayBuffer())
      const updatedUser = await window.screenTracker.uploadProfilePicture(image, file.type)
      let picture: string
      try {
        picture = await window.screenTracker.profilePicture(updatedUser.id)
      } catch (reason) {
        onProfileUpdated(updatedUser, null)
        setProfileError(true)
        setProfileMessage(
          `Picture uploaded, but it could not be displayed: ${
            reason instanceof Error ? reason.message : 'unknown error'
          }`,
        )
        return
      }
      onProfileUpdated(updatedUser, picture)
      setProfileError(false)
      setProfileMessage('Profile picture updated.')
    } catch (reason) {
      setProfileError(true)
      setProfileMessage(reason instanceof Error ? reason.message : 'Could not update profile picture.')
    } finally {
      setUpdatingProfile(false)
    }
  }

  async function removePicture() {
    setUpdatingProfile(true)
    setProfileMessage(null)
    try {
      const updatedUser = await window.screenTracker.deleteProfilePicture()
      onProfileUpdated(updatedUser, null)
      setProfileError(false)
      setProfileMessage('Profile picture removed.')
    } catch (reason) {
      setProfileError(true)
      setProfileMessage(reason instanceof Error ? reason.message : 'Could not remove profile picture.')
    } finally {
      setUpdatingProfile(false)
    }
  }

  return (
    <div className="page-content">
      <div className="page-heading">
        <div>
          <p className="eyebrow">PREFERENCES</p>
          <h1>Settings</h1>
          <p className="muted">Manage your daily goal and screen tracking preferences.</p>
        </div>
      </div>
      <div className="settings-stack">
        <section className="panel settings-card">
          <div className="panel-heading">
            <div>
              <h2>Account</h2>
              <p className="muted">You are signed in with this account.</p>
            </div>
            <span className="avatar">
              {profilePicture
                ? <img alt="" src={profilePicture} />
                : user.name.slice(0, 1).toUpperCase()}
            </span>
          </div>
          <strong>{user.name}</strong>
          <p className="muted">{user.email}</p>
          <div className="profile-picture-controls">
            <label className="button secondary upload-picture-button">
              {updatingProfile ? 'Saving…' : 'Choose profile picture'}
              <input
                accept="image/jpeg,image/png,image/webp"
                disabled={updatingProfile}
                onChange={(event) => {
                  const file = event.currentTarget.files?.[0]
                  event.currentTarget.value = ''
                  void uploadPicture(file)
                }}
                type="file"
              />
            </label>
            {user.profile_picture_url && (
              <button
                className="text-button"
                disabled={updatingProfile}
                onClick={() => void removePicture()}
                type="button"
              >
                Remove picture
              </button>
            )}
          </div>
          {profileMessage && (
            <p className={profileError ? 'form-error' : 'form-success'} role={profileError ? 'alert' : undefined}>
              {profileMessage}
            </p>
          )}
        </section>

        <section className="panel settings-card">
          <div className="panel-heading">
            <div>
              <h2>Daily focus goal</h2>
              <p className="muted">Set a target for productive time in your daily summary.</p>
            </div>
          </div>
          <div className="goal-form">
            <input
              max="16"
              min="1"
              onChange={(event) => setGoal(event.target.value)}
              step="0.5"
              type="number"
              value={goal}
            />
            <span>hours per day</span>
            <button className="button primary" onClick={saveGoal} type="button">Save goal</button>
          </div>
          {message && <p className={error ? 'form-error' : 'form-success'}>{message}</p>}
        </section>

        <section className="panel settings-card">
          <div className="panel-heading">
            <div>
              <h2>Tracking and privacy</h2>
              <p className="muted">Screen capture runs only during a focus session you confirm.</p>
            </div>
            <span className="status-pill">CONSENT REQUIRED</span>
          </div>
          <ul className="privacy-list">
            <li>A screenshot is captured immediately when a session starts, then every 10 seconds.</li>
            <li>Each capture is uploaded to your account and appears in Screenshot History.</li>
            <li>End the focus session at any time to stop capturing.</li>
          </ul>
        </section>
      </div>
    </div>
  )
}
