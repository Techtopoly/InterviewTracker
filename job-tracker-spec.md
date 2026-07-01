# Job Application Tracker — Project Spec

## 1. Overview

A locally-hosted web app for tracking the job application process end-to-end:
application metadata, interview phase progress, per-round notes, AI-assisted
resume/cover letter tailoring, interview story matching, and calendar-based
scheduling proposals.

**Stack**
- Backend: Python, FastAPI
- Database: SQLite (file-based, zero setup)
- Frontend: React (Vite) + Tailwind, served as a static SPA by FastAPI
- AI: Anthropic API (Claude) called server-side with your own API key
- Calendar: Google Calendar API (OAuth, free/busy + event creation)
- Resume sync: Google Docs API (read-only, same OAuth token as Calendar)

**Why this shape**: one process, one DB file, no external services except
Claude API and Google Calendar. Runs with `uvicorn` + a built frontend bundle.

---

## 2. Database Schema (SQLite)

```sql
CREATE TABLE applications (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    company         TEXT NOT NULL,
    position_title  TEXT NOT NULL,
    position_link   TEXT,
    date_submitted  DATE,
    resume_version  TEXT,           -- filename or version label used
    cover_letter_version TEXT,
    ats_score       REAL,           -- 0-100
    ats_notes       TEXT,           -- gaps/keywords identified
    resume_text     TEXT,           -- base resume content, reused by queue/bulk AI runs
    cover_letter_text TEXT,         -- base cover letter content
    total_phases    INTEGER,        -- expected number of interview rounds
    current_phase   INTEGER DEFAULT 0,
    status          TEXT DEFAULT 'applied',
        -- applied | screening | interviewing | offer | rejected | withdrawn
    final_result    TEXT,           -- offer | rejected | withdrawn | ghosted
    job_description TEXT,           -- raw JD text, stored for re-use in AI calls
    hiring_manager_name TEXT,
    hiring_manager_linkedin TEXT,   -- optional; if set, name links to this profile
    recruiter_name  TEXT,
    recruiter_linkedin TEXT,        -- optional; if set, name links to this profile
    last_contact_date TEXT,         -- 'YYYY-MM-DD'; manual, auto-bumped on scheduling confirm
    last_contact_name TEXT,
    resume_doc_id   TEXT,           -- connected Google Doc id, if synced
    cover_letter_doc_id TEXT,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE interview_rounds (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id  INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    phase_number    INTEGER NOT NULL,       -- 1, 2, 3...
    round_type      TEXT,                   -- phone screen, technical, panel, onsite, etc.
    scheduled_at    DATETIME,
    interviewer_names TEXT,
    pre_notes       TEXT,                   -- prep notes, what to emphasize
    post_notes      TEXT,                   -- how it went, follow-ups needed
    outcome         TEXT,                   -- pending | passed | failed | unknown
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE stories (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT NOT NULL,          -- short label, e.g. "Led migration under deadline"
    full_text       TEXT NOT NULL,          -- STAR-format story
    tags            TEXT,                   -- comma-separated: leadership, conflict, failure, scale...
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE story_matches (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id  INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    story_id        INTEGER NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    relevance_score REAL,                   -- 0-100, from Claude
    rationale       TEXT                    -- why Claude ranked it this way
);

-- Legacy batch row (proposed_slots/confirmed_slot are superseded by the
-- proposed_slots table below and left unused, per the additive-only
-- migration convention).
CREATE TABLE scheduling_proposals (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id  INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    proposed_slots  TEXT,                   -- JSON array of ISO datetime ranges (unused)
    sent_at         DATETIME,
    confirmed_slot  DATETIME                -- (unused)
);

-- One row per candidate slot from a propose() call; supports multiple
-- outstanding (pending) holds across applications plus a link to the
-- interview_round it was confirmed into.
CREATE TABLE proposed_slots (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    proposal_id    INTEGER NOT NULL REFERENCES scheduling_proposals(id) ON DELETE CASCADE,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    start_at       TEXT NOT NULL,           -- Pacific-aware ISO-8601 with offset
    end_at         TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'pending', -- pending | confirmed | discarded
    round_id       INTEGER REFERENCES interview_rounds(id) ON DELETE SET NULL,
    created_at     DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Full-day dates excluded from scheduling proposals (holidays, PTO, etc.).
CREATE TABLE blackout_dates (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    date  TEXT NOT NULL UNIQUE,             -- 'YYYY-MM-DD'
    label TEXT
);

-- --- Cost optimization: queue, bulk runs, and app settings ---

-- Single-row app configuration (id pinned to 1).
CREATE TABLE settings (
    id                  INTEGER PRIMARY KEY CHECK (id = 1),
    bulk_frequency_days INTEGER NOT NULL DEFAULT 1,   -- days between nightly bulk runs
    next_run_at         DATETIME,                     -- when the next bulk run is due
    last_run_at         DATETIME,
    budget_usd          REAL NOT NULL DEFAULT 0,      -- user-set spend budget for % + alerts
    model_score         TEXT NOT NULL DEFAULT 'claude-haiku-4-5-20251001',
    model_match         TEXT NOT NULL DEFAULT 'claude-haiku-4-5-20251001',
    model_tailor        TEXT NOT NULL DEFAULT 'claude-opus-4-8',
    work_start_hour     INTEGER NOT NULL DEFAULT 9,   -- global scheduling window (Pacific)
    work_end_hour       INTEGER NOT NULL DEFAULT 18
);

-- One row per nightly bulk run (summary + cost roll-up).
CREATE TABLE bulk_runs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
    finished_at      DATETIME,
    status           TEXT NOT NULL DEFAULT 'running', -- running | done | skipped | failed
    job_count        INTEGER NOT NULL DEFAULT 0,
    total_cost_usd   REAL NOT NULL DEFAULT 0,
    avg_cost_per_app REAL NOT NULL DEFAULT 0,
    note             TEXT
);

-- AI work queue + execution history. NULL bulk_run_id => still queued or run on demand.
CREATE TABLE ai_jobs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    task_type      TEXT NOT NULL,                    -- score | tailor | match
    status         TEXT NOT NULL DEFAULT 'queued',   -- queued | running | done | failed | skipped
    input_hash     TEXT,                             -- hash of inputs; skip if unchanged
    model          TEXT,
    input_tokens   INTEGER,
    output_tokens  INTEGER,
    cost_usd       REAL,
    bulk_run_id    INTEGER REFERENCES bulk_runs(id) ON DELETE SET NULL,
    batch_id       TEXT,                             -- Message Batches API id
    error          TEXT,
    created_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
    completed_at   DATETIME
);
```

---

## 3. Backend API Endpoints (FastAPI)

### Applications
- `GET /api/applications` — list all, filterable by status; each row includes a computed `upcoming_interview` (soonest future `interview_rounds.scheduled_at`, or `null`)
- `POST /api/applications` — create
- `GET /api/applications/{id}` — detail, includes rounds + story matches
- `PATCH /api/applications/{id}` — update any field
- `DELETE /api/applications/{id}`

### Interview Rounds
- `POST /api/applications/{id}/rounds` — add a round
- `PATCH /api/rounds/{id}` — update notes/outcome/schedule
- `DELETE /api/rounds/{id}`

### Stories
- `GET /api/stories`
- `POST /api/stories`
- `PATCH /api/stories/{id}`
- `DELETE /api/stories/{id}`

### AI — Claude API integration
- `POST /api/ai/score-resume`
  - Input: `application_id` (pulls stored `job_description` + resume text)
  - Output: ATS-style score 0-100, matched keywords, missing keywords, gaps
  - Writes to `applications.ats_score` / `ats_notes`
- `POST /api/ai/tailor-documents`
  - Input: `application_id`, base resume text, base cover letter text
  - Output: tailored resume draft + tailored cover letter draft (markdown)
  - Saved as files in `/data/generated/{application_id}/`
- `POST /api/ai/match-stories`
  - Input: `application_id`
  - Pulls all rows from `stories`, sends story bank + JD to Claude
  - Output: ranked list with relevance scores + rationale
  - Writes to `story_matches`

### Settings & cost optimization
- `GET /api/settings` — single-row config (bulk frequency, budget, per-task models, global scheduling window); created with cost-smart defaults on first read
- `PATCH /api/settings` — update any of: `bulk_frequency_days`, `budget_usd`, `model_score`, `model_match`, `model_tailor`, `work_start_hour`, `work_end_hour`
- `GET /api/settings/blackout-dates` — list global full-day scheduling blackout dates
- `POST /api/settings/blackout-dates` — add a blackout date `{date, label?}` (409 if already present)
- `DELETE /api/settings/blackout-dates/{id}` — remove a blackout date

### AI work queue
- `GET /api/queue` — list queued jobs (optionally `?application_id=`), with company/position
- `POST /api/queue` — enqueue `{application_id, task_type}` for the nightly bulk run (409 if already queued; score/tailor require a base resume)
- `DELETE /api/queue/{job_id}` — remove a queued item
- `POST /api/queue/run-now` — run an application's queued jobs immediately (synchronous, bypasses the discounted nightly batch)

### Bulk run (nightly, Message Batches API — 50% cheaper)
- `POST /api/bulk/run` — start a bulk run now: dedup unchanged work, skip if the queue is empty, submit the rest as one batch, finalize when ended
- `GET /api/bulk/runs` — recent bulk-run history (job count, total cost, avg cost/app, status)
- `GET /api/bulk/summary` — cost tracker: cumulative spend, budget, `percent_used`, `thresholds_crossed` (20/50/80), `alert_level`, last-run avg cost/app
- An in-process scheduler (APScheduler) fires the run when `settings.next_run_at` passes and polls running batches to finalize them. Disabled with `DISABLE_SCHEDULER=1`.

### Calendar
All scheduling assumes Pacific time (`America/Los_Angeles`, correctly resolved to PST/PDT
per date via `zoneinfo`). Proposed slots never fall on today, a weekend, a global blackout
date, or off the half-hour, and always avoid every other pending/confirmed slot (across
all applications) by at least a 30-minute buffer, in addition to real Calendar busy blocks.
- `GET /api/calendar/availability?days=7` — pulls free/busy from Google Calendar, returns open blocks
- `POST /api/calendar/propose` — given `application_id` + desired slot length, generates N candidate times honoring the global working-hours window and blackout dates; persists each as a `proposed_slots` row (`status='pending'`) and returns `{proposal_id, slots: [{id, start, end, status}]}`
- `GET /api/calendar/slots?status=pending|confirmed` — list proposed slots across all applications (joined with company/position), backing the Scheduling page's table view
- `POST /api/calendar/slots/{id}/discard` — drop a pending slot (404 missing, 409 if not pending)
- `POST /api/calendar/confirm` — `{slot_id, round_id?, round_type?, interviewer_names?, summary?}`; creates the calendar event (with explicit Pacific `timeZone`), marks the slot `confirmed`, and links it to an `interview_rounds` row — attaches to `round_id` if given (404 if it belongs to a different application) or else creates a new round. Also bumps `applications.last_contact_date`/`last_contact_name` ("most recent wins": only if the slot's date is `>=` the current `last_contact_date`, or it's unset)

### Google Docs resume sync
Reuses the Calendar OAuth token (scope includes `documents.readonly`). Paste a Google
Doc share link or bare doc id; the endpoint fetches its plain text into the
application's base resume/cover-letter fields. Re-authorizing Calendar is required
once after upgrading to pick up the new scope (existing tokens don't gain scopes on
refresh), and the Google Docs API must be enabled in Google Cloud Console for the
OAuth client (separate from the Calendar API).
- `POST /api/applications/{id}/sync-resume-doc` — `{doc_url_or_id}` → fetches the doc's text into `resume_text`, remembers `resume_doc_id`
- `POST /api/applications/{id}/sync-cover-letter-doc` — same, for `cover_letter_text`/`cover_letter_doc_id`
- 400 for an unparseable link, 401 if Calendar isn't authorized, 403 if the token lacks the Docs scope (re-authorize), 502 on other Google errors

---

## 4. AI Prompt Design (Claude API calls)

All AI endpoints call `POST https://api.anthropic.com/v1/messages` server-side
(API key in `.env`, never exposed to frontend).

**ATS scoring prompt pattern:**
```
You are scoring resume-to-job-description fit.
JD: {job_description}
Resume: {resume_text}

Return JSON only:
{
  "score": <0-100>,
  "matched_keywords": [...],
  "missing_keywords": [...],
  "summary": "<2-3 sentence gap analysis>"
}
```

**Tailoring prompt pattern:**
```
JD: {job_description}
Base resume: {resume_text}
Base cover letter: {cover_letter_text}

Produce a tailored resume (reordered/reworded bullets, same facts, no fabrication)
and a tailored cover letter (3 paragraphs, specific to this role).
Return JSON: { "resume_md": "...", "cover_letter_md": "..." }
```

**Story matching prompt pattern:**
```
JD: {job_description}
Stories: [{ "id":.., "title":.., "full_text":.. }, ...]

Rank which stories best fit likely interview questions for this role.
Return JSON: [{ "story_id":.., "relevance_score":.., "rationale":".." }, ...]
```

Use low `max_tokens` for scoring (structured JSON), higher for tailoring (full drafts).
Always strip markdown code fences before `JSON.parse`.

---

## 5. Calendar Integration

- OAuth 2.0 with Google Calendar API, installed-app flow (local redirect URI, e.g. `http://localhost:8000/oauth/callback`)
- Store refresh token locally in `.env` or a local `token.json` (gitignored)
- Logic for non-overlapping proposals:
  1. Fetch busy blocks for next N days via `freebusy.query`
  2. Generate candidate slots within working hours (configurable, e.g. 9am–6pm)
  3. Filter out anything overlapping busy blocks
  4. Return top 3–5 candidates spaced across different days
- Confirm step creates a real calendar event via `events.insert`

---

## 6. Frontend Pages

- **Dashboard** — table of all applications: company, phase progress (e.g. "2/4"), status, ATS score, last updated. Filter by status.
- **Application Detail** — all fields editable inline; JD paste box; "Score Resume" / "Tailor Documents" / "Match Stories" buttons that call AI endpoints and show results inline; interview rounds list with expandable pre/post notes.
- **Stories Library** — CRUD for story bank, tag-based filtering.
- **Scheduling** — pick an application, generate proposed slots, copy as text or send confirm.
- **New Application** — quick-add form (company, title, link, JD paste).

---

## 7. File Structure

```
job-tracker/
├── backend/
│   ├── main.py              # FastAPI app, route registration
│   ├── db.py                 # SQLite connection + schema init
│   ├── models.py              # pydantic schemas
│   ├── routes/
│   │   ├── applications.py
│   │   ├── rounds.py
│   │   ├── stories.py
│   │   ├── ai.py             # Claude API calls
│   │   └── calendar.py       # Google Calendar integration
│   ├── data/
│   │   ├── tracker.db
│   │   └── generated/        # tailored resume/cover letter outputs
│   └── .env                  # ANTHROPIC_API_KEY, Google OAuth creds
├── frontend/
│   ├── src/
│   │   ├── pages/
│   │   ├── components/
│   │   └── api.ts            # fetch wrappers
│   └── vite.config.ts
└── README.md
```

---

## 8. Build Phases (for Claude Code)

1. **Schema + backend skeleton** — SQLite init, FastAPI app, CRUD for `applications`, `interview_rounds`, `stories`
2. **Frontend shell** — Dashboard + Application Detail + New Application form, wired to CRUD endpoints
3. **AI integration** — `/api/ai/*` routes, JD paste field, inline results display
4. **Stories library + matching** — CRUD UI, match-stories button + results
5. **Calendar integration** — OAuth flow, availability endpoint, proposal generator, confirm-to-event
6. **Polish** — status badges, phase progress bar, search/filter on dashboard

Build and test each phase before moving to the next; Calendar OAuth is the
most fragile piece and should come last so the rest of the app is usable
without it.
