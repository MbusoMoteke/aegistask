# AegisTask: Phase 1, the Autonomous First-Step Builder

When you create a task, AegisTask saves it straight away and hands it to a background **Initiation Agent**. The agent does the hardest first 10% of the work: a research briefing with sources, an outline and opening draft, boilerplate code, or a milestone plan. When you open the task, real work is already there.

```
POST /tasks ──► Postgres (status=initializing) ──► Redis queue ──► Celery worker
                                                                     │
                                         claim: initializing → generating (atomic)
                                                                     │
                               Claude or OpenAI + web_search  ──► submit_first_step
                                                                     │
                                   Artifact v1 saved, status → ready_for_user
```

## Quick start

### Option A: Docker (full stack)

```bash
cp .env.example .env          # pick a provider and add its API key
docker compose up --build
```

API docs: http://localhost:8000/docs

### Option B: no Docker, no API key (fastest way to try it)

```bash
pip install -r requirements.txt
AEGIS_DATABASE_URL=sqlite:///./dev.db AEGIS_LLM_PROVIDER=fake AEGIS_CELERY_EAGER=true \
  uvicorn app.main:app --reload
```

To use a real model in this mode, set either `AEGIS_LLM_PROVIDER=openai` with `AEGIS_OPENAI_API_KEY=...`, or `AEGIS_LLM_PROVIDER=anthropic` with `AEGIS_ANTHROPIC_API_KEY=...`. In this mode (`AEGIS_CELERY_EAGER=true`) the agent runs in a background thread inside the API process, so `POST /tasks` returns straight away just as it does with a real worker. If `--reload` restarts the server mid-run, unfinished tasks are restarted on startup. For the full production layout (Redis plus separate workers), use Option A.

### Use it on your phone

The `mobile/` folder is an Expo app (task list, new task, rendered draft, checklist, regenerate). See **[mobile/README.md](mobile/README.md)**. In short:
1. Run `uvicorn app.main:app --host 0.0.0.0 --reload`.
2. In a second terminal, run `cd mobile`, `npm install`, then `npx expo start`.
3. Scan the QR code with Expo Go.

### Use it in the browser

Open **http://localhost:8000**, which redirects to `/ui`:

- **Tasks** (`/ui`): add a task (title, details, due date in local time) and see every task with its status, type, due date and estimate. Overdue tasks are flagged.
- **Task page** (`/ui/tasks/<id>`, also reachable at `/tasks/<id>/view`):
  - the draft rendered as a document, with tables and LaTeX maths (KaTeX)
  - **Copy Markdown** and **Download .md** buttons
  - a "Start here" checklist (ticks are saved in your browser only)
  - questions for you and the sources list
  - a regenerate box for feedback, and a version picker for comparing attempts
  - token and search counts

  The page updates by itself while the agent works.

The libraries it uses (marked, DOMPurify, KaTeX) are bundled in `app/static/vendor`, so it works offline. Agent output is sanitised with DOMPurify before display, and links open in a new tab.

### Try it with curl

```bash
curl -X POST localhost:8000/tasks -H 'content-type: application/json' \
  -d '{"title": "Research terabit transmission line waveguides"}'
# → 202 {"id": "...", "status": "initializing", ...}

curl localhost:8000/tasks/<id>
# → {"status": "ready_for_user", "artifact": {"content_markdown": "...", "next_actions": [...], "sources": [...]}}
```

## API

| Method | Path | What it does |
|---|---|---|
| `POST` | `/tasks` | Create a task and queue the Initiation Agent (202) |
| `GET` | `/tasks?status=ready_for_user` | List your tasks |
| `GET` | `/tasks/{id}` | Task plus its latest artifact |
| `GET` | `/tasks/{id}/artifacts` | Every artifact version |
| `POST` | `/tasks/{id}/regenerate` | Re-run the agent, with optional `{"feedback": "..."}` |
| `DELETE` | `/tasks/{id}` | Delete a task |

Task statuses: `initializing` → `generating` → `ready_for_user`, or `failed`.

## How the agent works (`app/agent/`)

- **`prompts.py`**: the system prompt tells Claude to *do* the first step rather than give advice, with a playbook for each task type (research, writing, coding, planning, admin). `submit_first_step` is a client tool used only as structured output. It returns the summary, Markdown content, next actions with time estimates, open questions, sources and a total time estimate.
- **`llm.py`**: the tool loop.
  - Anthropic's server-side `web_search` tool, capped by `AEGIS_AGENT_MAX_WEB_SEARCHES`
  - `pause_turn` resumption
  - a forced `tool_choice` if Claude finishes without submitting
  - payload validation, and rejection of submissions cut off by `max_tokens`
  - keeps only sources the model actually cited; pages the search returned but it never used are dropped (used only as a fallback when nothing was cited)
  - an iteration cap

  `FakeProvider` runs everything offline.
- **`openai_provider.py`**: the same contract on OpenAI's Responses API.
  - hosted `web_search`, capped with `max_tool_calls`
  - `submit_first_step` as a function tool; its JSON arguments are parsed and validated
  - if the model finishes without submitting, the conversation continues via `previous_response_id` with a forced `tool_choice`
  - keeps sources from `submit_first_step` and inline citations; the search's raw result list is a fallback only

  Switch providers with `AEGIS_LLM_PROVIDER`. Nothing else in the app changes.
- **`initiation.py`**: the job itself.
  1. Atomically claims the task, so two workers can never run the same task.
  2. Calls the LLM with **no DB transaction open**.
  3. Writes a versioned `Artifact`.

  It also records token use and search counts on each artifact for cost tracking.

## Reliability

| Failure | What happens |
|---|---|
| Wrong API key, no model access, unknown model | Fails on the first attempt; `last_error` says what to check |
| Other LLM error or bad output | Retried with backoff (30s, 60s, 120s…) up to `AEGIS_MAX_GENERATION_ATTEMPTS`, then `failed` with `last_error` set |
| Redis down when a task is created | Task stays `initializing`; the beat sweeper re-queues it every 60s once Redis is back |
| Worker crashes mid-run | `acks_late` returns the job to the queue; the sweeper also resets tasks stuck in `generating` |
| Same job delivered twice | The second worker loses the atomic claim and skips it |

## Tests

```bash
pytest -q
```

The tests cover the API end to end with an eager worker and the fake LLM. They also run the Anthropic tool loop against a stub client (pause_turn, forced submit, truncation, bad payloads, source merging) and check the claim race and sweeper recovery.

## Dates and times

- The API always returns UTC with an explicit offset (`...Z` or `+00:00`).
- A `due_at` sent without an offset, e.g. `2026-12-05T17:00`, is read as local time in `AEGIS_DEFAULT_TIMEZONE` (default `Africa/Johannesburg`).
- The agent is told the due date and today's date in local time, so drafts show the right deadline.

## Known gaps before production

- **UI**: `/ui` is a developer tool that stands in for the Expo app. It uses the same `X-User-Id` placeholder auth (the default `dev-user`).

- **Auth**: `X-User-Id` is a dev placeholder. Replace `current_user_id` in `app/main.py` with Supabase JWT verification.
- **Migrations**: tables are created on startup. Add Alembic before the schema changes.
- **Rate limits**: there's no per-user cap on agent runs yet. Each run costs real tokens.
- **More tools**: the spec also calls for document scraping and code execution. Add them as extra tools in `AnthropicProvider._tools()`.
