import csv
from datetime import date, datetime, time, timedelta, timezone
from io import StringIO
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import require_admin
from app.database.connection import get_db
from app.models.activity import Activity, ActivityType
from app.models.daily_stats import DailyStats
from app.models.screenshot import Screenshot
from app.models.session import TrackingSession
from app.models.user import Role, User
from app.schemas.user import AdminUserUpdate, UserRead
from app.services.tracking_stats_service import accrue_activity_interval


router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/overview")
def overview(
    date_value: date | None = Query(default=None, alias="date"),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    selected_date = date_value or datetime.now(timezone.utc).date()
    start = datetime.combine(selected_date, time.min, tzinfo=timezone.utc)
    end = start + timedelta(days=1)

    user_count = db.scalar(select(func.count(User.id))) or 0
    active_user_count = db.scalar(
        select(func.count(User.id)).where(User.is_active.is_(True))
    ) or 0
    active_session_count = db.scalar(
        select(func.count(TrackingSession.id)).where(TrackingSession.ended_at.is_(None))
    ) or 0
    session_count = db.scalar(
        select(func.count(TrackingSession.id)).where(
            TrackingSession.started_at >= start,
            TrackingSession.started_at < end,
        )
    ) or 0

    activity_rows = db.execute(
        select(
            Activity.label,
            func.count(Activity.id),
            func.avg(Activity.confidence),
        )
        .where(Activity.captured_at >= start, Activity.captured_at < end)
        .group_by(Activity.label)
    ).all()
    activity_counts = {label.value: 0 for label in ActivityType}
    confidence_by_label: dict[str, float | None] = {
        label.value: None for label in ActivityType
    }
    activity_count = 0
    confidence_total = 0.0
    for label, count, average in activity_rows:
        activity_counts[label.value] = count
        activity_count += count
        confidence_by_label[label.value] = float(average)
        confidence_total += float(average) * count

    seconds = db.execute(
        select(
            func.coalesce(func.sum(DailyStats.productive_sec), 0),
            func.coalesce(func.sum(DailyStats.media_sec), 0),
            func.coalesce(func.sum(DailyStats.gaming_sec), 0),
        ).where(DailyStats.date == selected_date)
    ).one()
    return {
        "date": selected_date.isoformat(),
        "user_count": user_count,
        "active_user_count": active_user_count,
        "inactive_user_count": user_count - active_user_count,
        "active_session_count": active_session_count,
        "session_count": session_count,
        "activity_count": activity_count,
        "category_counts": activity_counts,
        "category_seconds": {
            "productive": seconds[0],
            "media": seconds[1],
            "gaming": seconds[2],
        },
        "average_confidence": confidence_total / activity_count if activity_count else None,
        "average_confidence_by_label": confidence_by_label,
    }


@router.get("/sessions")
def list_sessions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    active_only: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    query = select(TrackingSession, User).join(User, TrackingSession.user_id == User.id)
    count_query = select(func.count(TrackingSession.id))
    if active_only:
        condition = TrackingSession.ended_at.is_(None)
        query = query.where(condition)
        count_query = count_query.where(condition)

    total = db.scalar(count_query) or 0
    rows = db.execute(
        query.order_by(TrackingSession.started_at.desc(), TrackingSession.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = []
    for session, user in rows:
        activity_count = db.scalar(
            select(func.count(Activity.id)).where(Activity.session_id == session.id)
        ) or 0
        items.append(
            {
                "id": session.id,
                "user_id": user.id,
                "user_name": user.name,
                "user_email": user.email,
                "device_name": session.device_name,
                "started_at": session.started_at,
                "ended_at": session.ended_at,
                "activity_count": activity_count,
            }
        )
    return {"items": items, "page": page, "page_size": page_size, "total": total}


@router.patch("/users/{user_id}", response_model=UserRead)
def update_user(
    user_id: UUID,
    payload: AdminUserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = db.get(User, str(user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    next_role = payload.role or user.role
    next_active = payload.is_active if payload.is_active is not None else user.is_active
    removing_admin_access = (
        user.role is Role.ADMIN
        and user.is_active
        and (next_role is not Role.ADMIN or not next_active)
    )
    if removing_admin_access:
        if user.id == admin.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You cannot disable or demote your own admin account.",
            )
        active_admin_count = db.scalar(
            select(func.count(User.id)).where(
                User.role == Role.ADMIN,
                User.is_active.is_(True),
            )
        ) or 0
        if active_admin_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="At least one active admin account must remain.",
            )

    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if not next_active:
        now = datetime.now(timezone.utc)
        active_sessions = db.scalars(
            select(TrackingSession).where(
                TrackingSession.user_id == user.id,
                TrackingSession.ended_at.is_(None),
            )
        )
        for session in active_sessions:
            latest_activity = db.scalar(
                select(Activity)
                .where(Activity.session_id == session.id)
                .order_by(Activity.captured_at.desc())
                .limit(1)
            )
            ended_at = max(now, latest_activity.captured_at) if latest_activity else now
            if latest_activity is not None:
                accrue_activity_interval(
                    db,
                    user.id,
                    latest_activity.label,
                    latest_activity.captured_at,
                    ended_at,
                )
            session.ended_at = ended_at
    db.commit()
    db.refresh(user)
    return user


@router.get("/activities/export")
def export_activities(
    user_id: UUID | None = None,
    label: ActivityType | None = None,
    date_value: date | None = Query(default=None, alias="date"),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    query = (
        select(Activity, TrackingSession, User, Screenshot)
        .join(TrackingSession, Activity.session_id == TrackingSession.id)
        .join(User, TrackingSession.user_id == User.id)
        .outerjoin(Screenshot, Screenshot.activity_id == Activity.id)
    )
    if user_id is not None:
        query = query.where(TrackingSession.user_id == str(user_id))
    if label is not None:
        query = query.where(Activity.label == label)
    if date_value is not None:
        start = datetime.combine(date_value, time.min, tzinfo=timezone.utc)
        query = query.where(
            Activity.captured_at >= start,
            Activity.captured_at < start + timedelta(days=1),
        )

    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "activity_id",
            "user_id",
            "user_name",
            "user_email",
            "session_id",
            "device_name",
            "label",
            "confidence",
            "captured_at",
            "screenshot_id",
            "file_size",
        ]
    )
    for activity, session, user, screenshot in db.execute(
        query.order_by(Activity.captured_at.desc(), Activity.id.desc())
    ):
        writer.writerow(
            [
                activity.id,
                user.id,
                _spreadsheet_safe(user.name),
                _spreadsheet_safe(user.email),
                session.id,
                _spreadsheet_safe(session.device_name or ""),
                activity.label.value,
                activity.confidence,
                activity.captured_at.isoformat(),
                screenshot.id if screenshot else "",
                screenshot.file_size if screenshot else "",
            ]
        )
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="admin-activities.csv"'},
    )


def _spreadsheet_safe(value: str) -> str:
    if value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{value}"
    return value
