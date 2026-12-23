from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database.connection import get_db
from app.models.session import TrackingSession
from app.models.user import User
from app.models.activity import Activity
from app.schemas.session import SessionEnd, SessionRead, SessionStart
from app.services.tracking_stats_service import accrue_activity_interval


router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.post("/start", response_model=SessionRead, status_code=status.HTTP_201_CREATED)
def start_session(
    payload: SessionStart,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if payload.device_name:
        # Prevent two active sessions from being created for the same named device.
        active = db.scalar(
            select(TrackingSession).where(
                TrackingSession.user_id == user.id,
                TrackingSession.device_name == payload.device_name,
                TrackingSession.ended_at.is_(None),
            )
        )
        if active:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Device already has an active session")
    session = TrackingSession(user_id=user.id, device_name=payload.device_name)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@router.patch("/{session_id}/end", response_model=SessionRead)
def end_session(
    session_id: str,
    payload: SessionEnd | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = db.scalar(
        select(TrackingSession).where(
            TrackingSession.id == session_id,
            TrackingSession.user_id == user.id,
        )
    )
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if session.ended_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Session has already ended")
    ended_at = payload.ended_at if payload else None
    if ended_at is None:
        ended_at = datetime.now(timezone.utc)
    if ended_at <= session.started_at:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="ended_at must be after started_at")
    latest_activity = db.scalar(
        select(Activity)
        .where(Activity.session_id == session.id)
        .order_by(Activity.captured_at.desc())
        .limit(1)
    )
    if latest_activity is not None:
        if ended_at < latest_activity.captured_at:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="ended_at must be after the latest activity sample",
            )
        # Close the final sample's interval when tracking stops.
        accrue_activity_interval(
            db,
            user.id,
            latest_activity.label,
            latest_activity.captured_at,
            ended_at,
        )
    session.ended_at = ended_at
    db.commit()
    db.refresh(session)
    return session
