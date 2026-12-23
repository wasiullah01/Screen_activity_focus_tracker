from datetime import date, datetime, time, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models.activity import ActivityType
from app.models.daily_stats import DailyStats


MAX_ACTIVITY_INTERVAL_SECONDS = 300
_STAT_COLUMNS = {
    ActivityType.PRODUCTIVE: "productive_sec",
    ActivityType.MEDIA: "media_sec",
    ActivityType.GAMING: "gaming_sec",
}


def accrue_activity_interval(
    db: Session,
    user_id: str,
    label: ActivityType,
    started_at: datetime,
    ended_at: datetime,
) -> None:
    # Normalize both samples before comparing or splitting them at UTC midnight.
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)
    else:
        started_at = started_at.astimezone(timezone.utc)
    if ended_at.tzinfo is None:
        ended_at = ended_at.replace(tzinfo=timezone.utc)
    else:
        ended_at = ended_at.astimezone(timezone.utc)
    if ended_at <= started_at:
        return
    # Only credit a short gap: a long pause between samples should not count as
    # continuous focus time.
    if (ended_at - started_at).total_seconds() > MAX_ACTIVITY_INTERVAL_SECONDS:
        ended_at = started_at + timedelta(seconds=MAX_ACTIVITY_INTERVAL_SECONDS)

    stat_column = _STAT_COLUMNS[label]
    # A sample interval can cross midnight, so credit each calendar day separately.
    while started_at < ended_at:
        next_day = datetime.combine(
            started_at.date() + timedelta(days=1),
            time.min,
            tzinfo=timezone.utc,
        )
        segment_end = min(ended_at, next_day)
        seconds = int((segment_end - started_at).total_seconds())
        if seconds:
            _increment_daily_stat(db, user_id, started_at.date(), stat_column, seconds)
        started_at = segment_end


def _increment_daily_stat(
    db: Session,
    user_id: str,
    stat_date: date,
    stat_column: str,
    seconds: int,
) -> None:
    values = {
        "id": str(uuid4()),
        "user_id": user_id,
        "date": stat_date,
        "productive_sec": 0,
        "media_sec": 0,
        "gaming_sec": 0,
        stat_column: seconds,
    }
    dialect_name = db.get_bind().dialect.name
    if dialect_name == "postgresql":
        statement = postgresql_insert(DailyStats).values(**values)
    elif dialect_name == "sqlite":
        statement = sqlite_insert(DailyStats).values(**values)
    else:
        stats = db.scalar(
            select(DailyStats)
            .where(DailyStats.user_id == user_id, DailyStats.date == stat_date)
            .with_for_update()
        )
        if stats is None:
            stats = DailyStats(**values)
            db.add(stats)
        else:
            setattr(stats, stat_column, getattr(stats, stat_column) + seconds)
        return

    # Atomic upsert prevents concurrent requests from losing accumulated seconds.
    statement = statement.on_conflict_do_update(
        index_elements=[DailyStats.user_id, DailyStats.date],
        set_={stat_column: getattr(DailyStats, stat_column) + seconds},
    )
    db.execute(statement)
