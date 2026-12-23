# Screen Activity Tracker — Desktop

This folder contains the desktop client and two client implementations:

- `electron-app/` — the primary React, Electron, and TypeScript application
- `engine/`, `services/`, `storage/`, `ui/`, and `workers/` — legacy Python
  Tkinter tracking modules

During a focus session, the Electron client captures the primary display every
10 seconds. Automatic mode asks the local model to classify the foreground
application window, while manual mode uses a fixed
`productive`, `media`, or `gaming` category. Full-screen screenshots are uploaded
for the current activity sample.

## Requirements

- Windows 10 or 11
- Python 3.11
- Node.js and npm
- The FastAPI backend running locally
- A model API running locally for automatic classification

## Start the services

Create the shared Python environment at the repository root once:

```powershell
cd F:\screen_activity_focus_tracker
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r "Local Test\desktop\requirements.txt"
```

Start the backend from a separate terminal:

```powershell
cd "F:\screen_activity_focus_tracker\Local Test\Backend"
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the Electron application from another terminal:

```powershell
cd "F:\screen_activity_focus_tracker\Local Test\desktop\electron-app"
npm install
npm run dev
```

`npm run dev` starts Vite, Electron, and the model API. The model API is
available at `http://127.0.0.1:8001`; the backend is available at
`http://127.0.0.1:8000`.

## Configuration

Set these environment variables in the terminal that starts `npm run dev`:

| Variable | Default | Purpose |
|---|---|---|
| `SCREEN_TRACKER_API_URL` | `http://127.0.0.1:8000/api/v1` | Backend API base URL |
| `SCREEN_TRACKER_MODEL_URL` | `http://127.0.0.1:8001` | Local model API base URL |

PowerShell example:

```powershell
$env:SCREEN_TRACKER_API_URL = "http://127.0.0.1:8000/api/v1"
$env:SCREEN_TRACKER_MODEL_URL = "http://127.0.0.1:8001"
npm run dev
```

## Application features

- Account registration and login
- Automatic or manually selected activity tracking
- Daily and weekly usage summaries
- Screenshot history with filtering
- Profile-picture upload and removal
- Role-based administrator dashboard
- Administrator account, session, and activity views
- Administrator activity CSV export

Authentication tokens are encrypted and stored in Electron's application data
directory. Automatic foreground-window detection uses Windows APIs.

## Build and checks

Build the Electron and renderer code:

```powershell
cd "F:\screen_activity_focus_tracker\Local Test\desktop\electron-app"
npm run build
npm run lint
```

Create a Windows NSIS installer:

```powershell
npm run package:win
```

The installer is written to `desktop\electron-app\release`. The backend,
model service, and deployment environment are separate release components.

## Legacy Python modules

The legacy Tkinter implementation can be run from the desktop folder:

```powershell
cd "F:\screen_activity_focus_tracker\Local Test"
.\.venv\Scripts\Activate.ps1
python -m desktop.main
```

Run its tests with:

```powershell
python -m pip install -r "desktop\requirements-dev.txt"
python -m pytest desktop\tests
```
