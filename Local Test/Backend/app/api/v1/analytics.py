from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database.connection import get_db
from app.models.user import User
from app.services.analytics_service import daily_summary, weekly_summary


router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/daily")
def daily(
    date_value: date = Query(alias="date"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return daily_summary(db, user.id, date_value)


@router.get("/weekly")
def weekly(
    week_start: date,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if week_start.weekday() != 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="week_start must be a Monday",
        )
    return weekly_summary(db, user.id, week_start)
