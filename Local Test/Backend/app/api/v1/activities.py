from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database.connection import get_db
from app.models.activity import Activity
from app.models.session import TrackingSession
from app.models.user import User
from app.schemas.session import ActivityCreate, ActivityRead
from app.services.tracking_stats_service import accrue_activity_interval


router = APIRouter(prefix="/activities", tags=["activities"])


@router.post("", response_model=ActivityRead, status_code=status.HTTP_201_CREATED)
def create_activity(
    payload: ActivityCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = db.get(TrackingSession, payload.session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if payload.captured_at < session.started_at or (
        session.ended_at is not None and payload.captured_at > session.ended_at
    ):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Capture time must be within its session")
    previous_activity = db.scalar(
        select(Activity)
        .where(Activity.session_id == session.id)
        .order_by(Activity.captured_at.desc())
        .limit(1)
    )
    if previous_activity is not None and payload.captured_at <= previous_activity.captured_at:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Activity timestamps must be later than the previous sample",
        )
    activity = Activity(**payload.model_dump())
    db.add(activity)
    db.flush()
    if previous_activity is not None:
        # Attribute the time since the prior screenshot to the prior label.
        accrue_activity_interval(
            db,
            user.id,
            previous_activity.label,
            previous_activity.captured_at,
            payload.captured_at,
        )
    db.commit()
    db.refresh(activity)
    return activity
