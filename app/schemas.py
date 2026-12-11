"""Pydantic request/response models."""

import uuid
from datetime import datetime, timezone
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from app.config import get_settings
from app.models import TaskStatus


def _as_utc(dt: datetime | None) -> datetime | None:
    """Always return timezone-aware UTC. Stored naive values (SQLite) are UTC."""
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


# Output datetimes always carry an explicit "+00:00".
UTCDateTime = Annotated[datetime, AfterValidator(_as_utc)]


class TaskCreate(BaseModel):
    title: str = Field(min_length=3, max_length=500, examples=["Research terabit transmission line waveguides"])
    description: str | None = Field(default=None, max_length=5000)
    due_at: datetime | None = Field(
        default=None,
        description="ISO 8601. Without an offset (e.g. 2026-12-05T17:00) it is read as the user's local time.",
        examples=["2026-12-05T17:00:00+02:00"],
    )

    @field_validator("due_at")
    @classmethod
    def _local_if_naive(cls, v: datetime | None) -> datetime | None:
        if v is None:
            return None
        if v.tzinfo is None:
            v = v.replace(tzinfo=ZoneInfo(get_settings().default_timezone))
        return v.astimezone(timezone.utc)


class RegenerateRequest(BaseModel):
    feedback: str | None = Field(
        default=None, max_length=2000, examples=["Focus on THz dielectric waveguides, skip optical fibre."]
    )


class NextAction(BaseModel):
    action: str
    estimated_minutes: int | None = None


class Source(BaseModel):
    title: str | None = None
    url: str


class ArtifactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version: int
    summary: str
    content_markdown: str
    next_actions: list[NextAction]
    open_questions: list[str]
    sources: list[Source]
    model: str
    input_tokens: int
    output_tokens: int
    web_searches: int
    created_at: UTCDateTime


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    due_at: UTCDateTime | None
    status: TaskStatus
    task_type: str | None
    estimated_total_minutes: int | None
    generation_attempts: int
    last_error: str | None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class TaskDetail(TaskOut):
    artifact: ArtifactOut | None = None
