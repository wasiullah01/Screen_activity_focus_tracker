from datetime import datetime
from enum import Enum
from uuid import uuid4

from sqlalchemy import Enum as SQLAlchemyEnum, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UTCDateTime, UUIDType


class ActivityType(str, Enum):
    PRODUCTIVE = "productive"
    MEDIA = "media"
    GAMING = "gaming"


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=lambda: str(uuid4()))
    session_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    label: Mapped[ActivityType] = mapped_column(
        SQLAlchemyEnum(
            ActivityType,
            name="ActivityType",
            values_callable=lambda types: [activity_type.value for activity_type in types],
        ),
        nullable=False,
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
