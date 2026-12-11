"""Tests for the Anthropic tool loop (with a stub client) and the worker recovery logic."""

import uuid
from datetime import timedelta
from types import SimpleNamespace as NS

import pytest

from app.agent.initiation import Outcome, claim_task, find_stale_tasks, run_initiation
from app.agent.llm import AgentError, AnthropicProvider, FakeProvider
from app.agent.prompts import SUBMIT_TOOL_NAME
from app.config import Settings
from app.db import session_scope
from app.models import Task, TaskStatus, utcnow

GOOD_INPUT = {
    "task_type": "research",
    "summary": "Wrote a briefing.",
    "content_markdown": "# Briefing\n...",
    "next_actions": [{"action": "Read section 1", "estimated_minutes": 5}],
    "sources": [{"title": "Cited", "url": "https://a.example"}],
    "estimated_total_minutes": 90,
}


def resp(stop_reason, *blocks, searches=0):
    return NS(
        stop_reason=stop_reason,
        content=list(blocks),
        usage=NS(input_tokens=100, output_tokens=50, server_tool_use=NS(web_search_requests=searches)),
    )


def text(t):
    return NS(type="text", text=t)


def submit(inp=GOOD_INPUT):
    return NS(type="tool_use", name=SUBMIT_TOOL_NAME, id="toolu_1", input=inp)


def search_result(*urls):
    return NS(type="web_search_tool_result", content=[NS(type="web_search_result", url=u, title=u) for u in urls])


class StubClient:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        self.messages = self

    def create(self, **kwargs):
        # Snapshot the messages list, since the provider mutates it between calls.
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.responses.pop(0)


def provider(client, **overrides):
    s = Settings(llm_provider="anthropic", anthropic_api_key="x", **overrides)
    return AnthropicProvider(s, client=client)


# --- AnthropicProvider loop -------------------------------------------------


def test_direct_submit():
    c = StubClient(resp("tool_use", text("done"), submit()))
    r = provider(c).run("task")
    assert r.payload.summary == "Wrote a briefing."
    assert r.input_tokens == 100 and r.output_tokens == 50
    tools = c.calls[0]["tools"]
    assert tools[0]["type"] == "web_search_20250305" and tools[0]["max_uses"] == 5
    assert "tool_choice" not in c.calls[0]


def cited_text(*urls):
    return NS(type="text", text="...", citations=[
        NS(type="web_search_result_location", url=u, title=f"T {u}") for u in urls
    ])


def test_pause_turn_is_resumed_and_only_cited_sources_kept():
    c = StubClient(
        resp("pause_turn", search_result("https://a.example", "https://b.example", "https://c.example"), searches=1),
        resp("tool_use", cited_text("https://c.example"), submit(), searches=1),
    )
    r = provider(c).run("task")
    assert len(c.calls) == 2
    # Second call resends the paused assistant turn as-is.
    assert c.calls[1]["messages"][-1]["role"] == "assistant"
    assert r.web_searches == 2
    # a: listed in submit_first_step. c: cited inline. b: only seen in search -> dropped.
    assert [s["url"] for s in r.sources] == ["https://a.example", "https://c.example"]
    assert r.sources[0]["title"] == "Cited"


def test_search_results_are_fallback_when_nothing_cited():
    c = StubClient(resp("tool_use", search_result("https://seen.example"), submit({**GOOD_INPUT, "sources": []})))
    assert [s["url"] for s in provider(c).run("task").sources] == ["https://seen.example"]


def test_end_turn_without_submit_forces_tool():
    c = StubClient(resp("end_turn", text("here is my work")), resp("tool_use", submit()))
    provider(c).run("task")
    assert c.calls[1]["tool_choice"] == {"type": "tool", "name": SUBMIT_TOOL_NAME}
    assert c.calls[1]["messages"][-1]["role"] == "user"


def test_search_error_block_is_ignored():
    err = NS(type="web_search_tool_result", content=NS(type="web_search_tool_result_error", error_code="max_uses_exceeded"))
    c = StubClient(resp("tool_use", err, submit()))
    assert provider(c).run("task").payload.task_type == "research"


def test_truncated_submit_raises():
    c = StubClient(resp("max_tokens", submit()))
    with pytest.raises(AgentError, match="max_tokens"):
        provider(c).run("task")


def test_invalid_payload_raises():
    c = StubClient(resp("tool_use", submit({"summary": "no content"})))
    with pytest.raises(AgentError, match="invalid"):
        provider(c).run("task")


def test_unexpected_client_tool_raises():
    c = StubClient(resp("tool_use", NS(type="tool_use", name="rm_rf", id="t", input={})))
    with pytest.raises(AgentError, match="unexpected"):
        provider(c).run("task")


def test_iteration_cap():
    c = StubClient(*[resp("pause_turn") for _ in range(3)])
    with pytest.raises(AgentError, match="no submission"):
        provider(c, agent_max_iterations=3).run("task")


# --- Worker logic -------------------------------------------------------------


def _make_task(**kw) -> uuid.UUID:
    with session_scope() as db:
        t = Task(user_id="u", title="A task", **kw)
        db.add(t)
        db.flush()
        return t.id


def test_claim_is_exclusive():
    tid = _make_task()
    with session_scope() as db:
        assert claim_task(db, tid) is True
    with session_scope() as db:
        assert claim_task(db, tid) is False  # second worker loses


def test_run_initiation_skips_ready_task():
    tid = _make_task(status=TaskStatus.ready_for_user)
    assert run_initiation(tid, FakeProvider(), Settings()) is Outcome.skipped


def test_sweeper_recovers_stuck_tasks():
    old = utcnow() - timedelta(hours=1)
    stuck_init = _make_task(status_changed_at=old)
    stuck_gen = _make_task(status=TaskStatus.generating, generation_attempts=1, status_changed_at=old)
    dead_gen = _make_task(status=TaskStatus.generating, generation_attempts=3, status_changed_at=old)
    fresh = _make_task()

    ids = set(find_stale_tasks(Settings()))
    assert ids == {stuck_init, stuck_gen}
    with session_scope() as db:
        assert db.get(Task, stuck_gen).status is TaskStatus.initializing
        assert db.get(Task, dead_gen).status is TaskStatus.failed
        assert db.get(Task, fresh).status is TaskStatus.initializing
