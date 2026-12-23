from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.activity import ActivityType


class SessionStart(BaseModel):
    device_name: str | None = Field(default=None, max_length=255)


class SessionEnd(BaseModel):
    ended_at: datetime | None = None

    @field_validator("ended_at")
    @classmethod
    def normalize_ended_at(cls, value):
        # Persist API timestamps consistently even when clients omit a timezone.
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        if value is not None:
            return value.astimezone(timezone.utc)
        return value


class SessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    device_name: str | None
    started_at: datetime
    ended_at: datetime | None


class ActivityCreate(BaseModel):
    session_id: str
    label: ActivityType
    confidence: float = Field(ge=0, le=1)
    captured_at: datetime

    @field_validator("captured_at")
    @classmethod
    def normalize_timestamp(cls, value):
        # Normalize before activity ordering and session-boundary checks.
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class ActivityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    label: ActivityType
    confidence: float
    captured_at: datetime
