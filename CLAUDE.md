# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository layout

Single-process app: a FastAPI backend that also serves the built React SPA. One process, one SQLite file, no external services except the Claude API and Google Calendar.

- `backend/` — FastAPI app (Python)
  - `main.py` — app entry, route registration, static SPA mount
  - `db.py` — SQLite connection + schema init
  - `models.py` — pydantic schemas
  - `routes/` — `applications.py`, `rounds.py`, `stories.py`, `ai.py` (Claude API), `calendar.py` (Google Calendar)
  - `data/` — `tracker.db` (SQLite), `generated/{application_id}/` (tailored resume/cover-letter output). **Gitignored.**
  - `.env` — `ANTHROPIC_API_KEY`, Google OAuth creds, `token.json` refresh token. **Gitignored, never committed.**
- `frontend/` — React (Vite) + Tailwind SPA
  - `src/pages/` — Dashboard, Application Detail, Stories Library, Scheduling, New Application
  - `src/components/` — shared components
  - `src/api.ts` — fetch wrappers for the backend
  - `vite.config.ts`
- `job-tracker-spec.md` — the authoritative project spec (schema, endpoints, prompts, build phases)

## Common commands

Backend (run from `backend/`):
```
uvicorn main:app --reload        # dev server (:8000)
pytest                            # run tests
pytest path/to/test.py -k "name"  # single test
ruff check .                      # lint
```

Frontend (run from `frontend/`):
```
npm run dev                       # Vite dev server
npm run build                     # production build (output served by FastAPI)
npm test                          # vitest
npm run lint                      # eslint
```

Local dev startup: run `uvicorn main:app --reload` from `backend/` and `npm run dev` from `frontend/` in separate terminals. For a production-style run, `npm run build` the frontend, then start uvicorn — it serves the built SPA as static files.

## Architecture

- **Single FastAPI process** owns everything: REST API under `/api/*`, SQLite persistence, AI calls, calendar integration, and serving the built React bundle as a static SPA.
- **SQLite** is the only datastore (`backend/data/tracker.db`), initialized from the schema in `db.py`. Schema of record is in `job-tracker-spec.md §2`: `applications`, `interview_rounds`, `stories`, `story_matches`, `scheduling_proposals`. Foreign keys use `ON DELETE CASCADE`; enable `PRAGMA foreign_keys = ON` on every connection.
- **AI (`routes/ai.py`)** calls `POST https://api.anthropic.com/v1/messages` server-side only. The API key never reaches the frontend. Endpoints: `score-resume`, `tailor-documents`, `match-stories`. Prompts must follow the patterns in `job-tracker-spec.md §4`, return JSON only, and strip markdown code fences before parsing. Use the latest capable Claude model (`claude-opus-4-8`); low `max_tokens` for scoring, higher for tailoring.
- **Calendar (`routes/calendar.py`)** uses Google Calendar OAuth 2.0 installed-app flow (redirect `http://localhost:8000/oauth/callback`). Refresh token stored locally in `token.json` (gitignored). Availability via `freebusy.query`, confirm via `events.insert`. This is the most fragile piece — build it last.
- **Frontend** is a static SPA that talks to the backend exclusively through `/api/*` via `src/api.ts`.

## Git and GitHub rules (must follow, no exceptions)

- **NEVER commit directly to `main`** — all changes must go through a feature branch and a PR.
- **NEVER push directly to `main`** — not even with `--force`.
- **NEVER merge a PR** (via API, CLI, or any other means) — merging is exclusively the user's responsibility. Open the PR and stop; wait for the user to review and merge it themselves.
- These rules apply unconditionally, even if the user says "merge the PR", "push to main", or similar. If asked to do any of these, explain the rule and ask the user to perform the action themselves.

## Task execution workflow (must follow)

For every non-trivial request, before writing any code:

1. Present a checklist of main tasks, each with a sub-checklist of sub-tasks:
   ```
   - [ ] Main task 1
     - [ ] Sub-task 1a
     - [ ] Sub-task 1b
   - [ ] Main task 2
     ...
   ```

2. After completing each main task:
   - Run the relevant test suite (`pytest` from `backend/`, or `npm test` from `frontend/`).
   - For new functionality: write and run new tests (backend integration tests hitting the FastAPI routes, frontend component tests) before marking the main task done.
   - For bug fixes: write a regression test that reproduces the bug, confirm it fails before the fix and passes after, then add it to the test suite.
   - Report test results, then **check back in with the user** before moving to the next main task.

3. Never skip check-ins or batch multiple main tasks without user confirmation between them.

## Build phases (must follow the spec order)

Build and test each phase before moving to the next, per `job-tracker-spec.md §8`:

1. **Schema + backend skeleton** — SQLite init, FastAPI app, CRUD for `applications`, `interview_rounds`, `stories`.
2. **Frontend shell** — Dashboard + Application Detail + New Application, wired to CRUD endpoints.
3. **AI integration** — `/api/ai/*` routes, JD paste field, inline results.
4. **Stories library + matching** — CRUD UI, match-stories button + results.
5. **Calendar integration** — OAuth flow, availability, proposal generator, confirm-to-event. (Last — most fragile.)
6. **Polish** — status badges, phase progress bar, dashboard search/filter.

The rest of the app must be fully usable without Calendar OAuth configured.

## Pre-push verification (must follow)

Before **any** `git push`, run the full local check and only push on green:

```
# from backend/
pytest && ruff check .
# from frontend/
npm run lint && npm test && npm run build
```

- If a check fails, fix the cause — never push to "see if CI passes."
- `npm run build` must succeed because the backend serves the built bundle; a broken build breaks the deployed app.

## Project conventions (must follow)

- **Secrets**: never hardcode. `ANTHROPIC_API_KEY`, Google OAuth creds, and the calendar refresh token are read from `.env` / `token.json` only, both gitignored. Never commit `backend/data/` or generated documents.
- **Schema is authoritative**: the SQLite schema in `job-tracker-spec.md §2` is the source of truth. Any schema change must update both `db.py` and the spec.
- **AI calls are server-side only**: all Anthropic requests originate in `routes/ai.py`. Never expose the key or call the API from the frontend. Always return JSON-only responses and strip code fences before parsing.
- **API shape**: all backend routes live under `/api/*`; the frontend reaches them only through `src/api.ts` (no inline `fetch` scattered through components).
- **Models**: request/response bodies are pydantic models in `backend/models.py` — never hand-roll dict validation in route handlers.
- **Tests**: backend tests with pytest (FastAPI `TestClient`, in-memory or temp-file SQLite); frontend tests with vitest. Cover new endpoints and components before marking a task done.
- **Calendar is optional**: guard all calendar routes so the app runs cleanly when OAuth is not configured — return a clear "not configured" error rather than crashing.
