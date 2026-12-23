# Screen Activity Tracker — Local Test

<p align="center">
  <img src="Screenshot%202026-12-23%20141328.png" alt="Desktop application overview" width="100%">
</p>

<p align="center">
  <img src="activities.png" alt="Activity review screen" width="49%">
  <img src="admin%20dashboard.png" alt="Administrator dashboard" width="49%">
</p>

This folder contains the local Screen Activity Tracker application: a desktop
client, a FastAPI backend, and a local image-classification model API.

## What’s here

- [`Backend/`](Backend/README.md) — authentication, session and activity
  tracking, screenshots, analytics, profiles, and administrator APIs.
- [`desktop/`](desktop/README.md) — Electron and React desktop app, plus the
  legacy Python desktop client.
- The screenshots above show the desktop overview, activity review, and
  administrator dashboard.

## Run locally

The desktop development app needs the backend running separately. Follow the
full setup instructions in the [desktop README](desktop/README.md).

1. Set up and start the backend using [Backend/README.md](Backend/README.md).
   It listens at `http://127.0.0.1:8000` by default.
2. Set up the Python model environment and start the desktop app from
   `desktop/electron-app`. The `npm run dev` command starts Electron and the
   model API (`http://127.0.0.1:8001`).

The desktop supports automatic AI classification and manual
`productive`, `media`, or `gaming` tracking. It captures the primary display
every 10 seconds during an active session and provides screenshot history and
daily/weekly summaries. Administrator accounts also have user, session, and
activity management tools.

## Requirements

- Windows 10 or 11 for automatic foreground-window detection
- Python 3.11
- Node.js and npm for the Electron app
- Backend database: SQLite for a simple local setup, or PostgreSQL

See the [backend guide](Backend/README.md) and
[desktop guide](desktop/README.md) for database configuration, commands,
environment variables, tests, and Windows installer instructions.
