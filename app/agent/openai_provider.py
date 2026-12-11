"""OpenAI provider for the Initiation Agent (Responses API).

Same contract as AnthropicProvider: hosted `web_search` does the research, and
`submit_first_step` (a function tool) carries the structured result back.
Differences from the Claude loop:
  - OpenAI runs web search inside a single request, so there is no pause_turn.
  - The function's arguments come back as a JSON string, not a dict.
  - Follow-up turns chain with previous_response_id instead of resending history.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.agent.llm import AgentError, AgentResult, _add_source, _merge_sources, _validate
from app.agent.prompts import FORCE_SUBMIT_MESSAGE, SUBMIT_TOOL, SUBMIT_TOOL_NAME, SYSTEM_PROMPT
from app.config import Settings

log = logging.getLogger(__name__)

# OpenAI's function tool is flat: {type, name, description, parameters}.
SUBMIT_FUNCTION = {
    "type": "function",
    "name": SUBMIT_TOOL["name"],
    "description": SUBMIT_TOOL["description"],
    "parameters": SUBMIT_TOOL["input_schema"],
    # strict mode would need additionalProperties=false and every field required;
    # we validate with Pydantic instead.
    "strict": False,
}


class OpenAIProvider:
    def __init__(self, settings: Settings, client: Any | None = None):
        self.settings = settings
        if client is None:
            import openai

            client = openai.OpenAI(api_key=settings.openai_api_key)
        self.client = client

    def run(self, user_message: str) -> AgentResult:
        s = self.settings
        cited: dict[str, dict[str, Any]] = {}
        searched: dict[str, dict[str, Any]] = {}
        in_tok = out_tok = searches = 0
        previous_id: str | None = None
        next_input: Any = [{"role": "user", "content": user_message}]
        force_submit = False

        for iteration in range(s.agent_max_iterations):
            kwargs: dict[str, Any] = dict(
                model=s.openai_model,
                instructions=SYSTEM_PROMPT,
                input=next_input,
                tools=[{"type": "web_search"}, SUBMIT_FUNCTION],
                max_output_tokens=s.agent_max_tokens,
                # Caps hosted tool calls (the searches) per request; +1 leaves room for the submit.
                max_tool_calls=s.agent_max_web_searches + 1,
                include=["web_search_call.action.sources"],
            )
            if previous_id:
                kwargs["previous_response_id"] = previous_id
            if force_submit:
                kwargs["tool_choice"] = {"type": "function", "name": SUBMIT_TOOL_NAME}

            resp = self.client.responses.create(**kwargs)

            usage = getattr(resp, "usage", None)
            in_tok += getattr(usage, "input_tokens", 0) or 0
            out_tok += getattr(usage, "output_tokens", 0) or 0

            submit = None
            for item in resp.output:
                kind = getattr(item, "type", None)
                if kind == "web_search_call":
                    searches += 1
                    _collect_action_sources(item, searched)
                elif kind == "message":
                    _collect_citations(item, cited)
                elif kind == "function_call" and item.name == SUBMIT_TOOL_NAME:
                    submit = item
                elif kind == "function_call":
                    raise AgentError(f"model called unexpected function: {item.name}")

            log.info("openai iteration=%s status=%s submit=%s", iteration, resp.status, bool(submit))

            if submit is not None:
                if resp.status == "incomplete":
                    raise AgentError("submit_first_step was cut off (response incomplete)")
                try:
                    raw = json.loads(submit.arguments)
                except json.JSONDecodeError as e:
                    raise AgentError(f"submit_first_step arguments were not valid JSON: {e}") from e
                payload = _validate(raw)
                return AgentResult(
                    payload=payload,
                    model=s.openai_model,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    web_searches=searches,
                    sources=_merge_sources(payload.sources, cited, searched),
                )

            # Finished without submitting: continue the same conversation and force the tool.
            previous_id = resp.id
            next_input = [{"role": "user", "content": FORCE_SUBMIT_MESSAGE}]
            force_submit = True

        raise AgentError(f"no submission after {s.agent_max_iterations} iterations")


def _collect_citations(message: Any, out: dict[str, dict[str, Any]]) -> None:
    """Inline url_citation annotations: pages the model actually cited."""
    for part in getattr(message, "content", None) or []:
        for ann in getattr(part, "annotations", None) or []:
            if getattr(ann, "type", None) == "url_citation":
                _add_source(out, ann.url, getattr(ann, "title", None))


def _collect_action_sources(call: Any, out: dict[str, dict[str, Any]]) -> None:
    """Every page the search returned, cited or not. Used only as a fallback."""
    action = getattr(call, "action", None)
    for src in getattr(action, "sources", None) or []:
        _add_source(out, getattr(src, "url", None), None)
