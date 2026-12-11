"""FastAPI app: Phase 1 task endpoints."""

import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import get_db, init_db
from app.models import Task, TaskStatus, utcnow
from app.schemas import ArtifactOut, RegenerateRequest, TaskCreate, TaskDetail, TaskOut
from app.worker import enqueue_initiation, recover_interrupted_tasks

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()  # MVP: create tables on startup. Move to Alembic before the schema changes.
    if get_settings().celery_eager:
        recover_interrupted_tasks()
    yield


app = FastAPI(title="AegisTask API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# --- Browser UI (dev tool until the Expo app exists) ---------------------------
# One HTML page that talks to the JSON API below; it routes on the URL itself.


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/ui")


@app.get("/ui", include_in_schema=False)
@app.get("/ui/tasks/{task_id}", include_in_schema=False)
def ui(task_id: uuid.UUID | None = None) -> FileResponse:
    return FileResponse(STATIC_DIR / "ui.html", media_type="text/html")


@app.get("/tasks/{task_id}/view", include_in_schema=False)
def view_task(task_id: uuid.UUID) -> RedirectResponse:
    return RedirectResponse(f"/ui/tasks/{task_id}")


def current_user_id(x_user_id: str = Header(default="dev-user", max_length=128)) -> str:
    """Placeholder auth: trusts an X-User-Id header.

    Replace with Supabase JWT verification (read `sub` from the bearer token)
    before this is exposed to the internet.
    """
    return x_user_id


def _get_owned_task(db: Session, task_id: uuid.UUID, user_id: str) -> Task:
    task = db.get(Task, task_id)
    if task is None or task.user_id != user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "task not found")
    return task


def _detail(task: Task) -> TaskDetail:
    out = TaskDetail.model_validate(task)
    if task.latest_artifact is not None:
        out.artifact = ArtifactOut.model_validate(task.latest_artifact)
    return out


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/tasks", response_model=TaskOut, status_code=status.HTTP_202_ACCEPTED)
def create_task(
    body: TaskCreate, db: Session = Depends(get_db), user_id: str = Depends(current_user_id)
) -> Task:
    task = Task(user_id=user_id, title=body.title.strip(), description=body.description, due_at=body.due_at)
    db.add(task)
    db.commit()  # commit BEFORE enqueueing so the worker can see the row
    enqueue_initiation(task.id)
    db.refresh(task)
    return task


@app.get("/tasks", response_model=list[TaskOut])
def list_tasks(
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user_id: str = Depends(current_user_id),
) -> list[Task]:
    q = select(Task).where(Task.user_id == user_id)
    if status_filter is not None:
        q = q.where(Task.status == status_filter)
    return list(db.scalars(q.order_by(Task.created_at.desc()).limit(limit)))


@app.get("/tasks/{task_id}", response_model=TaskDetail)
def get_task(task_id: uuid.UUID, db: Session = Depends(get_db), user_id: str = Depends(current_user_id)):
    return _detail(_get_owned_task(db, task_id, user_id))


@app.get("/tasks/{task_id}/artifacts", response_model=list[ArtifactOut])
def list_artifacts(task_id: uuid.UUID, db: Session = Depends(get_db), user_id: str = Depends(current_user_id)):
    return _get_owned_task(db, task_id, user_id).artifacts


@app.post("/tasks/{task_id}/regenerate", response_model=TaskOut, status_code=status.HTTP_202_ACCEPTED)
def regenerate(
    task_id: uuid.UUID,
    body: RegenerateRequest,
    db: Session = Depends(get_db),
    user_id: str = Depends(current_user_id),
) -> Task:
    task = _get_owned_task(db, task_id, user_id)
    if task.status in (TaskStatus.initializing, TaskStatus.generating):
        raise HTTPException(status.HTTP_409_CONFLICT, "the agent is already working on this task")
    task.status = TaskStatus.initializing
    task.status_changed_at = utcnow()
    task.regenerate_feedback = body.feedback
    task.generation_attempts = 0
    task.last_error = None
    db.commit()
    enqueue_initiation(task.id)
    db.refresh(task)
    return task


@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: uuid.UUID, db: Session = Depends(get_db), user_id: str = Depends(current_user_id)):
    db.delete(_get_owned_task(db, task_id, user_id))
    db.commit()
