from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from PIL import Image
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import UPLOAD_DIR
from app.core.security import require_admin
from app.database.connection import get_db
from app.models.activity import Activity, ActivityType
from app.models.screenshot import Screenshot
from app.models.session import TrackingSession
from app.models.user import User
from app.schemas.user import UserRead
from app.services.file_storage import resolve_upload_path


router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users")
def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=320),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = select(User)
    count_query = select(func.count()).select_from(User)
    if search:
        criterion = or_(
            User.email.ilike(f"%{search}%"),
            User.name.ilike(f"%{search}%"),
        )
        query = query.where(criterion)
        count_query = count_query.where(criterion)
    total = db.scalar(count_query) or 0
    users = db.scalars(query.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
    return {"items": [UserRead.model_validate(user) for user in users], "page": page, "page_size": page_size, "total": total}


@router.get("/activities")
def list_activities(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user_id: UUID | None = None,
    label: ActivityType | None = None,
    date_value: date | None = Query(default=None, alias="date"),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = (
        select(Activity, TrackingSession, User, Screenshot)
        .join(TrackingSession, Activity.session_id == TrackingSession.id)
        .join(User, TrackingSession.user_id == User.id)
        .outerjoin(Screenshot, Screenshot.activity_id == Activity.id)
    )
    count_query = (
        select(func.count(Activity.id))
        .join(TrackingSession, Activity.session_id == TrackingSession.id)
    )
    if user_id is not None:
        query = query.where(TrackingSession.user_id == str(user_id))
        count_query = count_query.where(TrackingSession.user_id == str(user_id))
    if label is not None:
        query = query.where(Activity.label == label)
        count_query = count_query.where(Activity.label == label)
    if date_value is not None:
        start = datetime.combine(date_value, time.min, tzinfo=timezone.utc)
        end = start + timedelta(days=1)
        query = query.where(Activity.captured_at >= start, Activity.captured_at < end)
        count_query = count_query.where(Activity.captured_at >= start, Activity.captured_at < end)

    total = db.scalar(count_query) or 0
    rows = db.execute(
        query.order_by(Activity.captured_at.desc(), Activity.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        {
            "id": activity.id,
            "user_id": tracking_session.user_id,
            "user_name": user.name,
            "user_email": user.email,
            "label": activity.label,
            "confidence": activity.confidence,
            "captured_at": activity.captured_at,
            "screenshot_id": screenshot.id if screenshot else None,
            "file_size": screenshot.file_size if screenshot else None,
        }
        for activity, tracking_session, user, screenshot in rows
    ]
    return {"items": items, "page": page, "page_size": page_size, "total": total}


@router.get("/activities/{activity_id}/image")
def get_activity_screenshot(
    activity_id: str,
    thumbnail: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    screenshot = db.scalar(
        select(Screenshot).where(Screenshot.activity_id == activity_id)
    )
    if screenshot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screenshot not found")
    image_path = resolve_upload_path(screenshot.file_path, UPLOAD_DIR)
    if image_path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screenshot file not found")
    if not thumbnail:
        return Response(content=image_path.read_bytes(), media_type=_image_media_type(image_path))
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


def _image_media_type(image_path: Path) -> str:
    return {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }.get(image_path.suffix.lower(), "application/octet-stream")
