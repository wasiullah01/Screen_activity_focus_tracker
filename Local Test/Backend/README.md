# Screen Activity Tracker — Backend

FastAPI service for authentication, focus sessions, activity samples,
screenshots, analytics, profile pictures, and administrator dashboards.

The API is served under `/api/v1`. Interactive documentation is available at
`/docs` and the health endpoint is `/health`.

## Technology

- FastAPI and Uvicorn
- SQLAlchemy and Alembic
- SQLite for local development or PostgreSQL for shared deployments
- Psycopg 3 PostgreSQL driver
- JWT bearer authentication
- Pillow for image processing

## Project structure

```text
Backend/
├── app/
│   ├── api/v1/          # Versioned HTTP and WebSocket routes
│   ├── core/            # Environment and security configuration
│   ├── database/        # SQLAlchemy and database setup
│   ├── models/          # Database models
│   ├── schemas/         # Request and response schemas
│   ├── services/        # Analytics, uploads, and tracking services
│   └── websockets/      # Live dashboard updates
├── alembic/             # Database migrations
├── tests/               # API tests
├── requirements.txt
└── requirements-dev.txt
```

## Setup

Run the following from the repository folder containing `Local Test`:

```powershell
cd "Local Test\Backend"
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` before starting the service:

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./screen_tracker.db` | SQLAlchemy database URL |
| `SECRET_KEY` | Random process secret | JWT signing secret; set a persistent value |
| `UPLOAD_DIR` | `./uploads` | Stored screenshot and profile-image directory |
| `MAX_UPLOAD_SIZE` | `10485760` | Maximum upload size in bytes |

SQLite requires no separate database server. For PostgreSQL, create a database
and set `DATABASE_URL` in `.env`, for example:

```text
postgresql+psycopg://screen_tracker_app:<password>@127.0.0.1:5432/screen_tracker
```

Prepare the database and start the API:

```powershell
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## API overview

- `POST /api/v1/auth/register` and `POST /api/v1/auth/login` create accounts and
  return bearer tokens.
- `GET /api/v1/auth/me` returns the authenticated user.
- `/api/v1/sessions` starts and ends focus sessions.
- `/api/v1/activities` records model or manual activity samples.
- `/api/v1/screenshots` uploads and lists screenshot history.
- `/api/v1/analytics` provides daily and weekly totals.
- `/api/v1/users` manages the signed-in user's profile picture.
- `/api/v1/admin` exposes account, session, activity, and export operations.

New accounts receive the `user` role. An administrator must promote a trusted
account using the admin API or database administration. Regular users can only
access their own sessions, activity, screenshots, and profile picture.

### Activity and analytics behavior

Activity samples are accepted for one of `productive`, `media`, or `gaming`.
Each new sample closes the previous sample interval. Ending a session closes
the final interval. Gaps are capped at 300 seconds and split at UTC midnight;
the first sample has no preceding interval.

These totals are approximations based on capture cadence, not measured
foreground-window timelines. A missing daily-statistics row returns zero
totals. Prediction confidence is model output confidence, not a measured
model-accuracy score.

## Running tests

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

## Troubleshooting

- Database table errors: run `alembic upgrade head`.
- PostgreSQL connection errors: verify the server, database name, credentials,
  and `DATABASE_URL`.
- Upload errors: verify `UPLOAD_DIR` is writable and the file is within
  `MAX_UPLOAD_SIZE`.
- A new `SECRET_KEY` invalidates existing bearer tokens.
