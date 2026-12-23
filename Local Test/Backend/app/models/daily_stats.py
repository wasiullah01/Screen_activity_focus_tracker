from datetime import date
from uuid import uuid4

from sqlalchemy import Date, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UUIDType


class DailyStats(Base):
    __tablename__ = "daily_stats"
    __table_args__ = (UniqueConstraint("user_id", "date", name="uq_user_date"),)

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    productive_sec: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    media_sec: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    gaming_sec: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
