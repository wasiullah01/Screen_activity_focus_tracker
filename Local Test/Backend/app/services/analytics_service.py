from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.daily_stats import DailyStats


def daily_summary(db: Session, user_id: str, day: date) -> dict:
    stats = db.scalar(
        select(DailyStats).where(DailyStats.user_id == user_id, DailyStats.date == day)
    )
    return {
        "date": day.isoformat(),
        "productive_sec": stats.productive_sec if stats else 0,
        "media_sec": stats.media_sec if stats else 0,
        "gaming_sec": stats.gaming_sec if stats else 0,
    }


def weekly_summary(db: Session, user_id: str, week_start: date) -> dict:
    days = [
        daily_summary(db, user_id, week_start + timedelta(days=offset))
        for offset in range(7)
    ]
    return {
        "week_start": week_start.isoformat(),
        "productive_sec": sum(day["productive_sec"] for day in days),
        "media_sec": sum(day["media_sec"] for day in days),
        "gaming_sec": sum(day["gaming_sec"] for day in days),
        "days": days,
    }
