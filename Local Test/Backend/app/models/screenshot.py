from datetime import datetime
from uuid import uuid4

from sqlalchemy import ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UTCDateTime, UUIDType
from app.models.user import utc_now


class Screenshot(Base):
    __tablename__ = "screenshots"

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=lambda: str(uuid4()))
    activity_id: Mapped[str] = mapped_column(
        UUIDType,
        ForeignKey("activities.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
