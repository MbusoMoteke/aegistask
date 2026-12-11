"""The Initiation Agent job: claim a task, run the LLM, store the artifact.

Kept free of Celery so it can be called and tested directly.
"""

from __future__ import annotations

import enum
import logging
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.agent.llm import AgentError, FirstStepProvider
from app.agent.prompts import build_user_message
from app.config import Settings
from app.db import session_scope
from app.models import Artifact, Task, TaskStatus, utcnow

log = logging.getLogger(__name__)


class Outcome(str, enum.Enum):
    ready = "ready"
    skipped = "skipped"  # another worker already has it, or it isn't waiting
    retry = "retry"      # failed, will be retried
    failed = "failed"    # failed for the last time


def format_local(dt: datetime, tz: ZoneInfo) -> str:
    """Render a stored (UTC) datetime in the user's timezone, e.g. 'Saturday 28 November 2026, 14:45 (SAST)'."""
    if dt.tzinfo is None:  # SQLite hands back naive datetimes; they are UTC
        dt = dt.replace(tzinfo=timezone.utc)
    local = dt.astimezone(tz)
    return f"{local:%A %d %B %Y, %H:%M} ({local.tzname()})"


def claim_task(db: Session, task_id: uuid.UUID) -> bool:
    """Atomically move initializing -> generating. Only one worker can win."""
    result = db.execute(
        update(Task)
        .where(Task.id == task_id, Task.status == TaskStatus.initializing)
        .values(
            status=TaskStatus.generating,
            generation_attempts=Task.generation_attempts + 1,
            status_changed_at=utcnow(),
        )
    )
    return result.rowcount == 1


def run_initiation(task_id: uuid.UUID, provider: FirstStepProvider, settings: Settings) -> Outcome:
    # 1. Claim the task and build the prompt (short transaction).
    with session_scope() as db:
        if not claim_task(db, task_id):
            log.info("task %s not claimable, skipping", task_id)
            return Outcome.skipped
        task = db.get(Task, task_id)
        prev = task.latest_artifact
        tz = ZoneInfo(settings.default_timezone)
        user_message = build_user_message(
            title=task.title,
            description=task.description,
            due_at_iso=format_local(task.due_at, tz) if task.due_at else None,
            today_iso=datetime.now(tz).strftime("%A %d %B %Y"),
            feedback=task.regenerate_feedback,
            previous_summary=prev.summary if prev else None,
        )
        attempts = task.generation_attempts

    # 2. Call the LLM with no DB transaction open (this can take a minute or more).
    try:
        result = provider.run(user_message)
    except Exception as e:  # noqa: BLE001 - any provider failure is handled the same way
        return _record_failure(task_id, attempts, settings, e)

    # 3. Store the artifact and flip the status.
    with session_scope() as db:
        task = db.get(Task, task_id)
        p = result.payload
        db.add(
            Artifact(
                task_id=task.id,
                version=len(task.artifacts) + 1,
                summary=p.summary,
                content_markdown=p.content_markdown,
                next_actions=[a.model_dump() for a in p.next_actions],
                open_questions=p.open_questions,
                sources=result.sources,
                model=result.model,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                web_searches=result.web_searches,
            )
        )
        task.status = TaskStatus.ready_for_user
        task.status_changed_at = utcnow()
        task.task_type = p.task_type
        task.estimated_total_minutes = p.estimated_total_minutes
        task.last_error = None
        task.regenerate_feedback = None
    log.info("task %s ready (tokens in=%s out=%s searches=%s)",
             task_id, result.input_tokens, result.output_tokens, result.web_searches)
    return Outcome.ready


# Errors that will fail identically on every retry: bad key, no access, unknown model.
# Matched by class name so this works for both the anthropic and openai SDKs.
PERMANENT_ERRORS = {
    "AuthenticationError": "Check your API key",
    "PermissionDeniedError": "Your API key has no access to this model or feature",
    "NotFoundError": "Check the model name in your settings",
}


def _record_failure(task_id: uuid.UUID, attempts: int, settings: Settings, err: Exception) -> Outcome:
    hint = PERMANENT_ERRORS.get(type(err).__name__)
    final = hint is not None or attempts >= settings.max_generation_attempts
    log.warning("task %s attempt %s failed (final=%s): %s", task_id, attempts, final, err)
    with session_scope() as db:
        task = db.get(Task, task_id)
        prefix = f"{hint}. " if hint else ""
        task.last_error = f"{prefix}{type(err).__name__}: {err}"[:2000]
        task.status = TaskStatus.failed if final else TaskStatus.initializing
        task.status_changed_at = utcnow()
    return Outcome.failed if final else Outcome.retry


def find_stale_tasks(settings: Settings) -> list[uuid.UUID]:
    """Recover tasks lost to a dead broker or a crashed worker. Returns IDs to enqueue."""
    now = utcnow()
    to_enqueue: list[uuid.UUID] = []
    with session_scope() as db:
        stuck_generating = db.scalars(
            select(Task).where(
                Task.status == TaskStatus.generating,
                Task.status_changed_at < now - timedelta(minutes=settings.stale_generating_minutes),
            )
        ).all()
        for t in stuck_generating:
            if t.generation_attempts >= settings.max_generation_attempts:
                t.status = TaskStatus.failed
                t.last_error = t.last_error or "worker timed out"
            else:
                t.status = TaskStatus.initializing
                to_enqueue.append(t.id)
            t.status_changed_at = now

        stuck_initializing = db.scalars(
            select(Task.id).where(
                Task.status == TaskStatus.initializing,
                Task.status_changed_at < now - timedelta(minutes=settings.stale_initializing_minutes),
            )
        ).all()
        to_enqueue.extend(stuck_initializing)
    return to_enqueue
