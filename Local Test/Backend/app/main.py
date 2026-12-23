from fastapi import FastAPI

from app.api.v1 import (
    activities,
    admin_dashboard,
    analytics,
    auth,
    profiles,
    screenshots,
    sessions,
    users,
)
from app.websockets.dashboard import router as dashboard_router


app = FastAPI(title="Screen Activity Tracker API", version="1.0.0")
# Keep route registration centralized so the versioned API has one entry point.
app.include_router(auth.router, prefix="/api/v1")
app.include_router(sessions.router, prefix="/api/v1")
app.include_router(activities.router, prefix="/api/v1")
app.include_router(screenshots.router, prefix="/api/v1")
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(users.router, prefix="/api/v1")
app.include_router(admin_dashboard.router, prefix="/api/v1")
app.include_router(profiles.router, prefix="/api/v1")
app.include_router(dashboard_router)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}
