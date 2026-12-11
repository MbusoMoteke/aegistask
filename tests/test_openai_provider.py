"""Tests for the OpenAI Responses API loop, using a stub client."""

import json
from types import SimpleNamespace as NS

import pytest

from app.agent.llm import AgentError, get_provider
from app.agent.openai_provider import OpenAIProvider
from app.agent.prompts import SUBMIT_TOOL_NAME
from app.config import Settings

GOOD_ARGS = json.dumps({
    "task_type": "writing",
    "summary": "Drafted an outline.",
    "content_markdown": "# Outline",
    "next_actions": [{"action": "Read the outline", "estimated_minutes": 5}],
    "sources": [{"title": "Cited", "url": "https://a.example"}],
    "estimated_total_minutes": 60,
})


def resp(*items, status="completed", rid="resp_1"):
    return NS(id=rid, status=status, output=list(items), usage=NS(input_tokens=200, output_tokens=80))


def search(*urls):
    return NS(type="web_search_call", action=NS(type="search", sources=[NS(type="url", url=u) for u in urls]))


def message(*cites):
    anns = [NS(type="url_citation", url=u, title=f"T {u}") for u in cites]
    return NS(type="message", content=[NS(type="output_text", text="...", annotations=anns)])


def submit(args=GOOD_ARGS):
    return NS(type="function_call", name=SUBMIT_TOOL_NAME, call_id="call_1", arguments=args)


class StubClient:
    """Mimics client.responses.create(...)."""

    def __init__(self, *queued):
        self._queue = list(queued)
        self.calls = []
        self.responses = NS(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return self._queue.pop(0)


def provider(client, **kw):
    return OpenAIProvider(Settings(llm_provider="openai", openai_api_key="x", **kw), client=client)


def test_search_then_submit_in_one_request():
    c = StubClient(resp(search("https://b.example"), message("https://a.example", "https://c.example"), submit()))
    r = provider(c).run("task")
    assert r.payload.task_type == "writing"
    assert r.web_searches == 1
    assert r.input_tokens == 200 and r.model == "gpt-5.5"
    urls = [s["url"] for s in r.sources]
    assert urls[0] == "https://a.example" and r.sources[0]["title"] == "Cited"
    # b was only returned by the search, never cited: dropped.
    assert urls == ["https://a.example", "https://c.example"]
    call = c.calls[0]
    assert call["tools"][0] == {"type": "web_search"}
    assert call["tools"][1]["type"] == "function" and call["tools"][1]["name"] == SUBMIT_TOOL_NAME
    assert call["max_tool_calls"] == 6
    assert "previous_response_id" not in call and "tool_choice" not in call


def test_no_submit_forces_function_on_same_conversation():
    c = StubClient(resp(message(), rid="resp_A"), resp(submit(), rid="resp_B"))
    provider(c).run("task")
    second = c.calls[1]
    assert second["previous_response_id"] == "resp_A"
    assert second["tool_choice"] == {"type": "function", "name": SUBMIT_TOOL_NAME}


def test_incomplete_response_raises():
    with pytest.raises(AgentError, match="cut off"):
        provider(StubClient(resp(submit(), status="incomplete"))).run("task")


def test_bad_json_raises():
    with pytest.raises(AgentError, match="not valid JSON"):
        provider(StubClient(resp(submit('{"summary": ')))).run("task")


def test_unexpected_function_raises():
    bad = NS(type="function_call", name="delete_everything", call_id="c", arguments="{}")
    with pytest.raises(AgentError, match="unexpected"):
        provider(StubClient(resp(bad))).run("task")


def test_get_provider_requires_key():
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        get_provider(Settings(llm_provider="openai", openai_api_key=None))
    assert isinstance(get_provider(Settings(llm_provider="openai", openai_api_key="x")), OpenAIProvider)


def test_uncited_search_results_used_only_as_fallback():
    no_sources = json.dumps({**json.loads(GOOD_ARGS), "sources": []})
    c = StubClient(resp(search("https://only-seen.example"), message(), submit(no_sources)))
    assert [s["url"] for s in provider(c).run("task").sources] == ["https://only-seen.example"]
