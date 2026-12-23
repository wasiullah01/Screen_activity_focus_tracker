from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, Response
from PIL import Image
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import UPLOAD_DIR
from app.core.security import get_current_user
from app.database.connection import get_db
from app.models.activity import Activity, ActivityType
from app.models.screenshot import Screenshot
from app.models.session import TrackingSession
from app.models.user import User
from app.services.file_storage import resolve_upload_path
from app.services.screenshot_service import store_screenshot


router = APIRouter(prefix="/screenshots", tags=["screenshots"])


class ScreenshotRead(BaseModel):
    id: str
    activity_id: str
    file_path: str
    file_size: int
    created_at: datetime


class ScreenshotHistoryItem(BaseModel):
    id: str
    activity_id: str
    label: ActivityType
    confidence: float
    captured_at: datetime
    created_at: datetime
    file_size: int
    image_url: str


def _history_query(user_id: str):
    # Join through the session so every history query is scoped to its owner.
    return (
        select(Screenshot, Activity)
        .join(Activity, Screenshot.activity_id == Activity.id)
        .join(TrackingSession, Activity.session_id == TrackingSession.id)
        .where(TrackingSession.user_id == user_id)
    )


@router.get("")
def screenshot_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    label: ActivityType | None = None,
    date_value: date | None = Query(default=None, alias="date"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = _history_query(user.id)
    count_query = (
        select(func.count(Screenshot.id))
        .select_from(Screenshot)
        .join(Activity, Screenshot.activity_id == Activity.id)
        .join(TrackingSession, Activity.session_id == TrackingSession.id)
        .where(TrackingSession.user_id == user.id)
    )
    if label is not None:
        criterion = Activity.label == label
        query = query.where(criterion)
        count_query = count_query.where(criterion)
    if date_value is not None:
        start = datetime.combine(date_value, time.min, tzinfo=timezone.utc)
        end = start + timedelta(days=1)
        criterion = Activity.captured_at >= start, Activity.captured_at < end
        query = query.where(*criterion)
        count_query = count_query.where(*criterion)

    total = db.scalar(count_query) or 0
    rows = db.execute(
        query.order_by(Activity.captured_at.desc(), Screenshot.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        ScreenshotHistoryItem(
            id=screenshot.id,
            activity_id=activity.id,
            label=activity.label,
            confidence=activity.confidence,
            captured_at=activity.captured_at,
            created_at=screenshot.created_at,
            file_size=screenshot.file_size,
            image_url=f"/api/v1/screenshots/{screenshot.id}/image",
        )
        for screenshot, activity in rows
    ]
    return {"items": items, "page": page, "page_size": page_size, "total": total}


@router.get("/{screenshot_id}/image")
def get_screenshot_image(
    screenshot_id: str,
    thumbnail: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    screenshot = db.scalar(
        select(Screenshot)
        .join(Activity, Screenshot.activity_id == Activity.id)
        .join(TrackingSession, Activity.session_id == TrackingSession.id)
        .where(
            Screenshot.id == screenshot_id,
            TrackingSession.user_id == user.id,
        )
    )
    if screenshot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screenshot not found")

    image_path = resolve_upload_path(screenshot.file_path, UPLOAD_DIR)
    if image_path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screenshot file not found")
    if not thumbnail:
        return FileResponse(image_path)

    try:
        with Image.open(image_path) as image:
            image.thumbnail((360, 220))
            output = BytesIO()
            image.convert("RGB").save(output, format="JPEG", quality=78, optimize=True)
    except (OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Screenshot image is invalid",
        ) from exc
    return Response(content=output.getvalue(), media_type="image/jpeg")


@router.post("/upload", response_model=ScreenshotRead, status_code=status.HTTP_201_CREATED)
async def upload_screenshot(
    activity_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    activity = db.scalar(
        select(Activity)
        .join(TrackingSession, Activity.session_id == TrackingSession.id)
        .where(Activity.id == activity_id, TrackingSession.user_id == user.id)
    )
    if activity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity not found")
    if db.scalar(select(Screenshot.id).where(Screenshot.activity_id == activity.id)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Activity already has a screenshot")
    storage_key, file_size = await store_screenshot(file)
    # Keep image bytes on disk; the database stores a key and size linked to the activity.
    screenshot = Screenshot(
        activity_id=activity.id,
        file_path=storage_key,
        file_size=file_size,
    )
    db.add(screenshot)
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        (UPLOAD_DIR / storage_key).unlink(missing_ok=True)
        raise
    db.refresh(screenshot)
    return screenshot
