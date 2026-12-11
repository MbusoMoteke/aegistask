"""End-to-end API tests: Celery runs eagerly, the LLM is the fake provider."""

from app.config import get_settings


def test_create_task_runs_agent_and_attaches_artifact(client):
    r = client.post("/tasks", json={"title": "Research terabit transmission line waveguides"})
    assert r.status_code == 202
    task_id = r.json()["id"]

    detail = client.get(f"/tasks/{task_id}").json()
    assert detail["status"] == "ready_for_user"
    assert detail["task_type"] == "research"
    assert detail["estimated_total_minutes"] == 120
    art = detail["artifact"]
    assert art["version"] == 1
    assert "terabit transmission line waveguides" in art["content_markdown"]
    assert art["next_actions"][0]["estimated_minutes"] == 5
    assert art["sources"][0]["url"].startswith("https://")


def test_tasks_are_scoped_to_user(client):
    task_id = client.post("/tasks", json={"title": "Write cover letter"}, headers={"X-User-Id": "alice"}).json()["id"]
    assert client.get(f"/tasks/{task_id}", headers={"X-User-Id": "bob"}).status_code == 404
    assert client.get("/tasks", headers={"X-User-Id": "bob"}).json() == []
    assert len(client.get("/tasks", headers={"X-User-Id": "alice"}).json()) == 1


def test_list_filter_by_status(client):
    client.post("/tasks", json={"title": "Task one"})
    assert len(client.get("/tasks", params={"status": "ready_for_user"}).json()) == 1
    assert client.get("/tasks", params={"status": "failed"}).json() == []


def test_regenerate_creates_new_version_and_passes_feedback(client, monkeypatch):
    from app.agent import llm

    seen = []
    real_run = llm.FakeProvider.run
    monkeypatch.setattr(llm.FakeProvider, "run", lambda self, msg: (seen.append(msg), real_run(self, msg))[1])

    task_id = client.post("/tasks", json={"title": "Plan FM lab report"}).json()["id"]
    r = client.post(f"/tasks/{task_id}/regenerate", json={"feedback": "Focus on the receiver only"})
    assert r.status_code == 202

    arts = client.get(f"/tasks/{task_id}/artifacts").json()
    assert [a["version"] for a in arts] == [1, 2]
    assert client.get(f"/tasks/{task_id}").json()["artifact"]["version"] == 2
    assert "Focus on the receiver only" in seen[1]
    assert "<previous_attempt_summary>" in seen[1]


def test_validation(client):
    assert client.post("/tasks", json={"title": "x"}).status_code == 422


def test_failure_retries_then_marks_failed(client, monkeypatch):
    from app.agent import llm

    calls = {"n": 0}

    def boom(self, msg):
        calls["n"] += 1
        raise llm.AgentError("model fell over")

    monkeypatch.setattr(llm.FakeProvider, "run", boom)
    task_id = client.post("/tasks", json={"title": "Doomed task"}).json()["id"]

    detail = client.get(f"/tasks/{task_id}").json()
    assert detail["status"] == "failed"
    assert calls["n"] == get_settings().max_generation_attempts
    assert "model fell over" in detail["last_error"]
    assert detail["artifact"] is None


def test_retry_then_success(client, monkeypatch):
    from app.agent import llm

    real_run = llm.FakeProvider.run
    calls = {"n": 0}

    def flaky(self, msg):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("overloaded")
        return real_run(self, msg)

    monkeypatch.setattr(llm.FakeProvider, "run", flaky)
    task_id = client.post("/tasks", json={"title": "Flaky task"}).json()["id"]
    detail = client.get(f"/tasks/{task_id}").json()
    assert detail["status"] == "ready_for_user"
    assert detail["last_error"] is None
    assert detail["generation_attempts"] == 2


def test_cannot_regenerate_while_generating(client):
    from app.db import session_scope
    from app.models import Task, TaskStatus

    task_id = client.post("/tasks", json={"title": "Busy task"}).json()["id"]
    import uuid

    with session_scope() as db:
        db.get(Task, uuid.UUID(task_id)).status = TaskStatus.generating
    assert client.post(f"/tasks/{task_id}/regenerate", json={}).status_code == 409


def test_delete(client):
    task_id = client.post("/tasks", json={"title": "Delete me"}).json()["id"]
    assert client.delete(f"/tasks/{task_id}").status_code == 204
    assert client.get(f"/tasks/{task_id}").status_code == 404


def test_datetimes_are_utc_and_naive_due_is_local_time(client):
    # 17:00 with no offset = 17:00 Johannesburg = 15:00 UTC.
    r = client.post("/tasks", json={"title": "Submit lab report", "due_at": "2026-12-05T17:00:00"})
    body = r.json()
    assert body["due_at"] == "2026-12-05T15:00:00Z" or body["due_at"].startswith("2026-12-05T15:00:00+00:00")
    assert body["created_at"].endswith(("Z", "+00:00"))
    # Explicit offsets are respected.
    r2 = client.post("/tasks", json={"title": "Other", "due_at": "2026-12-05T17:00:00Z"})
    assert r2.json()["due_at"].startswith("2026-12-05T17:00:00")


def test_agent_sees_due_date_in_local_time(client, monkeypatch):
    from app.agent import llm

    seen = []
    real_run = llm.FakeProvider.run
    monkeypatch.setattr(llm.FakeProvider, "run", lambda self, msg: (seen.append(msg), real_run(self, msg))[1])
    client.post("/tasks", json={"title": "FM lab", "due_at": "2026-11-28T12:45:00Z"})
    assert "Saturday 28 November 2026, 14:45 (SAST)" in seen[0]


def test_auth_error_fails_immediately_with_hint(client, monkeypatch):
    from app.agent import llm

    class AuthenticationError(Exception):
        pass

    calls = {"n": 0}

    def bad_key(self, msg):
        calls["n"] += 1
        raise AuthenticationError("Error code: 401 - Incorrect API key provided")

    monkeypatch.setattr(llm.FakeProvider, "run", bad_key)
    task_id = client.post("/tasks", json={"title": "Needs a key"}).json()["id"]
    detail = client.get(f"/tasks/{task_id}").json()
    assert detail["status"] == "failed"
    assert calls["n"] == 1  # not retried
    assert detail["last_error"].startswith("Check your API key.")


def test_ui_pages_and_assets(client):
    assert client.get("/", follow_redirects=False).headers["location"] == "/ui"
    r = client.get("/ui")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    task_id = client.post("/tasks", json={"title": "UI task"}).json()["id"]
    assert client.get(f"/ui/tasks/{task_id}").status_code == 200
    assert client.get(f"/tasks/{task_id}/view", follow_redirects=False).headers["location"] == f"/ui/tasks/{task_id}"
    for asset in ["marked.min.js", "purify.min.js", "katex/katex.min.js", "katex/katex.min.css"]:
        assert client.get(f"/static/vendor/{asset}").status_code == 200, asset
    # UI routes stay out of the API docs.
    paths = client.get("/openapi.json").json()["paths"]
    assert "/ui" not in paths and "/tasks/{task_id}/view" not in paths


def test_background_thread_mode_returns_before_agent_finishes(client, monkeypatch):
    import threading

    from app.agent import llm
    from app.config import get_settings

    release = threading.Event()
    real_run = llm.FakeProvider.run

    def slow(self, msg):
        release.wait(5)
        return real_run(self, msg)

    monkeypatch.setattr(llm.FakeProvider, "run", slow)
    monkeypatch.setattr(get_settings(), "background_thread", True)
    r = client.post("/tasks", json={"title": "Slow task"})
    assert r.status_code == 202
    task_id = r.json()["id"]
    assert client.get(f"/tasks/{task_id}").json()["status"] in ("initializing", "generating")
    release.set()
    for t in threading.enumerate():
        if t.name == f"agent-{task_id}":
            t.join(5)
    assert client.get(f"/tasks/{task_id}").json()["status"] == "ready_for_user"


def test_recover_interrupted_tasks_restarts_them(client):
    import uuid

    from app.db import session_scope
    from app.models import Task, TaskStatus
    from app.worker import recover_interrupted_tasks

    with session_scope() as db:
        t = Task(user_id="dev-user", title="Cut off by reload", status=TaskStatus.generating, generation_attempts=1)
        db.add(t)
        db.flush()
        tid = t.id
    assert recover_interrupted_tasks() == 1
    detail = client.get(f"/tasks/{uuid.UUID(str(tid))}").json()
    assert detail["status"] == "ready_for_user"


def test_cors_allows_expo_web_preview(client):
    r = client.options("/tasks", headers={
        "Origin": "http://localhost:8081", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,x-user-id"})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:8081"
