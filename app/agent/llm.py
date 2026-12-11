"""LLM providers for the Initiation Agent.

`AnthropicProvider` runs the real tool loop:
  web search (server tool, run by Anthropic) -> write the work -> `submit_first_step`
  (client tool used purely as structured output).

`FakeProvider` returns deterministic output so the whole pipeline can run
locally and in tests without an API key.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel, Field, ValidationError

from app.agent.prompts import FORCE_SUBMIT_MESSAGE, SUBMIT_TOOL, SUBMIT_TOOL_NAME, SYSTEM_PROMPT
from app.config import Settings

log = logging.getLogger(__name__)

MAX_SOURCES = 15


class AgentError(Exception):
    """Raised when the agent can't produce a valid first step. Retryable."""


class _NextAction(BaseModel):
    action: str
    estimated_minutes: int | None = None


class _Source(BaseModel):
    title: str | None = None
    url: str


class FirstStepPayload(BaseModel):
    """Validated shape of the submit_first_step tool input."""

    task_type: str = "other"
    summary: str = Field(min_length=1)
    content_markdown: str = Field(min_length=1)
    next_actions: list[_NextAction] = Field(min_length=1)
    open_questions: list[str] = []
    sources: list[_Source] = []
    estimated_total_minutes: int | None = None


@dataclass
class AgentResult:
    payload: FirstStepPayload
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    web_searches: int = 0
    sources: list[dict[str, Any]] = field(default_factory=list)


class FirstStepProvider(Protocol):
    def run(self, user_message: str) -> AgentResult: ...


# --------------------------------------------------------------------------- #
# Anthropic
# --------------------------------------------------------------------------- #


class AnthropicProvider:
    def __init__(self, settings: Settings, client: Any | None = None):
        self.settings = settings
        if client is None:
            import anthropic

            client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self.client = client

    def _tools(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "web_search_20250305",
                "name": "web_search",
                "max_uses": self.settings.agent_max_web_searches,
            },
            SUBMIT_TOOL,
        ]

    def run(self, user_message: str) -> AgentResult:
        s = self.settings
        messages: list[dict[str, Any]] = [{"role": "user", "content": user_message}]
        cited: dict[str, dict[str, Any]] = {}
        searched: dict[str, dict[str, Any]] = {}
        in_tok = out_tok = searches = 0
        force_submit = False

        for iteration in range(s.agent_max_iterations):
            kwargs: dict[str, Any] = dict(
                model=s.agent_model,
                max_tokens=s.agent_max_tokens,
                system=SYSTEM_PROMPT,
                messages=messages,
                tools=self._tools(),
            )
            if force_submit:
                kwargs["tool_choice"] = {"type": "tool", "name": SUBMIT_TOOL_NAME}

            resp = self.client.messages.create(**kwargs)

            usage = getattr(resp, "usage", None)
            in_tok += getattr(usage, "input_tokens", 0) or 0
            out_tok += getattr(usage, "output_tokens", 0) or 0
            stu = getattr(usage, "server_tool_use", None)
            searches += getattr(stu, "web_search_requests", 0) or 0

            _collect_search_sources(resp.content, cited, searched)
            submit = next(
                (b for b in resp.content if b.type == "tool_use" and b.name == SUBMIT_TOOL_NAME),
                None,
            )
            log.info("agent iteration=%s stop_reason=%s submit=%s", iteration, resp.stop_reason, bool(submit))

            if submit is not None:
                if resp.stop_reason == "max_tokens":
                    raise AgentError("submit_first_step was cut off by max_tokens")
                payload = _validate(submit.input)
                return AgentResult(
                    payload=payload,
                    model=s.agent_model,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    web_searches=searches,
                    sources=_merge_sources(payload.sources, cited, searched),
                )

            if resp.stop_reason == "pause_turn":
                # Server-side search loop paused; send the turn back as-is to resume it.
                messages.append({"role": "assistant", "content": resp.content})
                continue

            if resp.stop_reason == "tool_use":
                names = [b.name for b in resp.content if b.type == "tool_use"]
                raise AgentError(f"model called unexpected client tool(s): {names}")

            # end_turn / max_tokens / stop_sequence without submitting: ask for the submission.
            messages.append({"role": "assistant", "content": resp.content})
            messages.append({"role": "user", "content": FORCE_SUBMIT_MESSAGE})
            force_submit = True

        raise AgentError(f"no submission after {s.agent_max_iterations} iterations")


def _validate(raw: Any) -> FirstStepPayload:
    try:
        return FirstStepPayload.model_validate(raw)
    except ValidationError as e:
        raise AgentError(f"invalid submit_first_step payload: {e}") from e


def _add_source(out: dict[str, dict[str, Any]], url: str | None, title: str | None) -> None:
    if not url:
        return
    existing = out.get(url)
    if existing is None:
        out[url] = {"title": title, "url": url}
    elif not existing.get("title") and title:
        existing["title"] = title


def _collect_search_sources(
    content: list[Any], cited: dict[str, dict[str, Any]], searched: dict[str, dict[str, Any]]
) -> None:
    """Split pages into ones the model cited in its text and ones it merely saw."""
    for block in content:
        kind = getattr(block, "type", None)
        if kind == "text":
            for c in getattr(block, "citations", None) or []:
                _add_source(cited, getattr(c, "url", None), getattr(c, "title", None))
        elif kind == "web_search_tool_result":
            results = getattr(block, "content", None)
            if not isinstance(results, list):  # error object, e.g. max_uses_exceeded
                continue
            for r in results:
                _add_source(searched, getattr(r, "url", None), getattr(r, "title", None))


def _merge_sources(
    listed: list[_Source],
    cited: dict[str, dict[str, Any]],
    searched: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Keep only sources the model actually used: the ones it listed, then inline citations.

    Pages the search returned but the model never cited are dropped. They are
    mostly noise (videos, slide dumps). They are used only as a fallback when
    the model cited nothing at all.
    """
    merged: dict[str, dict[str, Any]] = {}
    for src in listed:
        _add_source(merged, src.url, src.title)
    for url, src in cited.items():
        _add_source(merged, url, src.get("title"))
    if not merged:
        for url, src in searched.items():
            _add_source(merged, url, src.get("title"))
    for url, src in searched.items():  # borrow titles for listed URLs that came without one
        if url in merged and not merged[url].get("title"):
            merged[url]["title"] = src.get("title")
    return list(merged.values())[:MAX_SOURCES]


# --------------------------------------------------------------------------- #
# Fake (no network)
# --------------------------------------------------------------------------- #


class FakeProvider:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings

    def run(self, user_message: str) -> AgentResult:
        title = _between(user_message, "<title>", "</title>") or "your task"
        payload = FirstStepPayload(
            task_type="research",
            summary=f"[fake provider] Drafted a starter briefing and outline for '{title}'.",
            content_markdown=(
                f"# {title}\n\n## Briefing\n- Key concept 1\n- Key concept 2\n\n"
                "## Outline\n1. Introduction\n2. Background\n3. Analysis\n4. Conclusion\n"
            ),
            next_actions=[
                _NextAction(action="Skim the briefing and star the concept you'll lead with", estimated_minutes=5),
                _NextAction(action="Rewrite outline point 1 in your own words", estimated_minutes=10),
            ],
            open_questions=["How long should the final write-up be?"],
            sources=[_Source(title="Example source", url="https://example.com/source")],
            estimated_total_minutes=120,
        )
        return AgentResult(
            payload=payload, model="fake", sources=[s.model_dump() for s in payload.sources]
        )


def _between(text: str, start: str, end: str) -> str | None:
    i = text.find(start)
    j = text.find(end, i + len(start))
    return text[i + len(start) : j] if i != -1 and j != -1 else None


def get_provider(settings: Settings) -> FirstStepProvider:
    if settings.llm_provider == "fake":
        return FakeProvider(settings)
    if settings.llm_provider == "anthropic":
        if not settings.anthropic_api_key:
            raise RuntimeError("AEGIS_ANTHROPIC_API_KEY is required when AEGIS_LLM_PROVIDER=anthropic")
        return AnthropicProvider(settings)
    if settings.llm_provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("AEGIS_OPENAI_API_KEY is required when AEGIS_LLM_PROVIDER=openai")
        from app.agent.openai_provider import OpenAIProvider

        return OpenAIProvider(settings)
    raise RuntimeError(f"unknown AEGIS_LLM_PROVIDER: {settings.llm_provider!r}")
