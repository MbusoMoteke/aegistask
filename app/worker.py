"""Celery app: the Initiation Agent job and the stale-task sweeper.

Run:
  celery -A app.worker worker --loglevel=info
  celery -A app.worker beat   --loglevel=info   # for the sweeper
"""

import logging
import threading
import uuid

from celery import Celery

from app.agent.initiation import Outcome, find_stale_tasks, run_initiation
from app.agent.llm import get_provider
from app.config import get_settings

log = logging.getLogger(__name__)
settings = get_settings()

celery_app = Celery("aegistask", broker=settings.redis_url, backend=None)
celery_app.conf.update(
    task_acks_late=True,              # a crashed worker's job goes back on the queue
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,     # agent jobs are long; don't hoard them
    task_always_eager=settings.celery_eager,
    task_eager_propagates=True,
    timezone="UTC",
    beat_schedule={
        "requeue-stale-tasks": {"task": "aegis.requeue_stale_tasks", "schedule": 60.0},
    },
)


@celery_app.task(name="aegis.initiate_task", bind=True, max_retries=None)
def initiate_task(self, task_id: str) -> str:
    s = get_settings()
    outcome = run_initiation(uuid.UUID(task_id), get_provider(s), s)
    if outcome is Outcome.retry:
        # Exponential backoff: 30s, 60s, 120s... The attempt cap lives in the DB,
        # so the task flips to "failed" on its own once it's used up.
        countdown = 30 * (2 ** self.request.retries)
        if s.celery_eager:
            # Eager mode can't schedule a delayed retry; run again immediately.
            return initiate_task.run(task_id)
        raise self.retry(countdown=countdown)
    return outcome.value


@celery_app.task(name="aegis.requeue_stale_tasks")
def requeue_stale_tasks() -> int:
    ids = find_stale_tasks(get_settings())
    for task_id in ids:
        initiate_task.delay(str(task_id))
    if ids:
        log.info("re-queued %d stale task(s)", len(ids))
    return len(ids)


def _run_in_thread(task_id: str) -> None:
    try:
        initiate_task.delay(task_id)  # eager: runs right here, in this thread
    except Exception:  # noqa: BLE001
        log.exception("background run of task %s crashed", task_id)


def enqueue_initiation(task_id: uuid.UUID) -> None:
    """Called by the API after the task row is committed.

    - Celery mode: push to Redis. If the broker is down we log and move on; the
      task stays "initializing" and the sweeper picks it up once Redis is back.
    - Eager + background thread (local dev default): run in a daemon thread so
      the request returns immediately, like it would with a real worker.
    - Eager without thread (tests): run inline before the request returns.
    """
    s = get_settings()
    if s.celery_eager and s.background_thread:
        threading.Thread(target=_run_in_thread, args=(str(task_id),), daemon=True,
                         name=f"agent-{task_id}").start()
        return
    try:
        initiate_task.delay(str(task_id))
    except Exception:  # noqa: BLE001
        log.exception("could not enqueue task %s; the sweeper will retry", task_id)


def recover_interrupted_tasks() -> int:
    """Local dev (eager) only: restart tasks a previous server process left unfinished.

    With no separate worker, anything still "initializing" or "generating" at
    startup was cut off, e.g. by --reload. Celery deployments use the sweeper instead.
    """
    from sqlalchemy import select

    from app.db import session_scope
    from app.models import Task, TaskStatus, utcnow

    with session_scope() as db:
        stuck = db.scalars(
            select(Task).where(Task.status.in_([TaskStatus.initializing, TaskStatus.generating]))
        ).all()
        ids = []
        for t in stuck:
            t.status = TaskStatus.initializing
            t.status_changed_at = utcnow()
            ids.append(t.id)
    for task_id in ids:
        enqueue_initiation(task_id)
    if ids:
        log.info("restarted %d interrupted task(s)", len(ids))
    return len(ids)
