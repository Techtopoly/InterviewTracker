"""AI endpoints — server-side Claude calls only (the API key never reaches the
frontend). Prompts follow job-tracker-spec.md §4: JSON-only responses, code
fences stripped before parsing.

Cost optimizations live here:
- **Per-task model**: score/match/tailor each use the model configured in
  settings (cheap Haiku for the low-stakes tasks, Opus for tailoring).
- **Prompt caching**: the large, reused static content (JD+resume, or the whole
  stories library) is sent as a cached prefix so repeated calls in the same
  window only pay full price for it once.
- **Usage -> cost**: every call captures token usage and records an ai_jobs row
  with the computed cost, feeding the budget tracker and dedup.
- **Input-hash dedup**: `compute_input_hash`/`already_done` let the bulk engine
  skip work whose inputs haven't changed since the last successful run.
"""

import hashlib
import json
import os
import sqlite3
from dataclasses import dataclass

from fastapi import APIRouter, Depends, HTTPException

from db import get_conn, get_db_path
from models import MatchStoriesIn, ScoreResumeIn, TailorIn
from pricing import compute_cost
from routes.settings import ensure_settings

router = APIRouter(prefix="/api/ai", tags=["ai"])

MODEL = "claude-opus-4-8"  # fallback if settings are unavailable
PROMPT_VERSION = "v1"  # bump to invalidate all dedup hashes when prompts change


@dataclass
class AiResult:
    """Parsed model output plus the usage/cost of the call."""

    data: object
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float = 0.0
    input_hash: str = ""


def _strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        lines = t.splitlines()
        lines = lines[1:]  # drop opening ```json / ```
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]  # drop closing ```
        t = "\n".join(lines).strip()
    return t


def parse_json_response(text: str):
    """Strip code fences and parse JSON, raising 502 on malformed output.

    Shared by the synchronous path and the batch finalizer.
    """
    try:
        return json.loads(_strip_fences(text))
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=502, detail=f"AI returned invalid JSON: {e}")


def build_content(cache_prefix: str | None, prompt: str) -> list[dict]:
    """User-message content blocks: an optional cached static prefix + prompt."""
    content: list[dict] = []
    if cache_prefix:
        content.append(
            {"type": "text", "text": cache_prefix, "cache_control": {"type": "ephemeral"}}
        )
    content.append({"type": "text", "text": prompt})
    return content


def call_claude_json(
    system: str,
    prompt: str,
    max_tokens: int,
    *,
    model: str = MODEL,
    cache_prefix: str | None = None,
) -> AiResult:
    """Call the Anthropic Messages API and parse a JSON-only reply.

    ``cache_prefix`` is large static content (JD/resume/stories) marked with
    ``cache_control`` so it's cached across calls. Raises 503 if the API key
    isn't configured, 502 if the model returns something that isn't valid JSON.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="ANTHROPIC_API_KEY not configured")

    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": build_content(cache_prefix, prompt)}],
    )
    text = "".join(
        getattr(block, "text", "") for block in resp.content if getattr(block, "type", None) == "text"
    )
    data = parse_json_response(text)

    usage = getattr(resp, "usage", None)
    in_tok = getattr(usage, "input_tokens", 0) or 0
    out_tok = getattr(usage, "output_tokens", 0) or 0
    cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
    cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
    cost = compute_cost(
        model,
        in_tok,
        out_tok,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
    )
    return AiResult(
        data=data,
        model=model,
        input_tokens=in_tok,
        output_tokens=out_tok,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
        cost_usd=cost,
    )


def compute_input_hash(task_type: str, model: str, *parts) -> str:
    """Deterministic hash of everything that affects a task's output.

    If the hash matches a prior successful job, the work can be skipped.
    """
    h = hashlib.sha256()
    h.update(PROMPT_VERSION.encode())
    h.update(task_type.encode())
    h.update((model or "").encode())
    for p in parts:
        h.update(b"\x00")
        payload = p if isinstance(p, str) else json.dumps(p, sort_keys=True)
        h.update(payload.encode())
    return h.hexdigest()


def already_done(conn: sqlite3.Connection, application_id: int, task_type: str, input_hash: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM ai_jobs WHERE application_id = ? AND task_type = ? "
        "AND input_hash = ? AND status = 'done' LIMIT 1",
        (application_id, task_type, input_hash),
    ).fetchone()
    return row is not None


def record_job(
    conn: sqlite3.Connection,
    application_id: int,
    task_type: str,
    res: AiResult,
    *,
    status: str = "done",
    input_hash: str | None = None,
    bulk_run_id: int | None = None,
) -> None:
    """Persist an ai_jobs row capturing the model, tokens, and cost of a call."""
    ih = input_hash if input_hash is not None else (res.input_hash or None)
    conn.execute(
        "INSERT INTO ai_jobs (application_id, task_type, status, input_hash, model, "
        "input_tokens, output_tokens, cost_usd, bulk_run_id, completed_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
        (
            application_id,
            task_type,
            status,
            ih,
            res.model,
            res.input_tokens,
            res.output_tokens,
            res.cost_usd,
            bulk_run_id,
        ),
    )


def _get_app(conn: sqlite3.Connection, app_id: int):
    row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return dict(row)


TASK_TYPES = ("score", "tailor", "match")


@dataclass
class TaskPlan:
    """Everything needed to issue one task call, sync or batched."""

    task_type: str
    model: str
    system: str
    prompt: str
    cache_prefix: str
    max_tokens: int
    input_hash: str


# --- Plans: pure request-building (no I/O beyond reading stories) ---
def plan_score(application: dict, resume_text: str, model: str) -> TaskPlan:
    jd = application["job_description"] or ""
    if not jd.strip():
        raise HTTPException(status_code=400, detail="Application has no job_description to score against")
    cache_prefix = f"JOB DESCRIPTION:\n{jd}\n\nRESUME:\n{resume_text}"
    prompt = (
        "Using the job description and resume above, return JSON only:\n"
        '{\n  "score": <0-100>,\n  "matched_keywords": [...],\n'
        '  "missing_keywords": [...],\n  "summary": "<2-3 sentence gap analysis>"\n}'
    )
    return TaskPlan(
        "score",
        model,
        "You are scoring resume-to-job-description fit.",
        prompt,
        cache_prefix,
        1024,
        compute_input_hash("score", model, jd, resume_text),
    )


def plan_tailor(application: dict, resume_text: str, cover_letter_text: str, model: str) -> TaskPlan:
    jd = application["job_description"] or ""
    cache_prefix = (
        f"JOB DESCRIPTION:\n{jd}\n\nBASE RESUME:\n{resume_text}\n\n"
        f"BASE COVER LETTER:\n{cover_letter_text}"
    )
    prompt = (
        "Using the material above, produce a tailored resume (reordered/reworded "
        "bullets, same facts, no fabrication) and a tailored cover letter "
        "(3 paragraphs, specific to this role).\n"
        'Return JSON: { "resume_md": "...", "cover_letter_md": "..." }'
    )
    return TaskPlan(
        "tailor",
        model,
        "You tailor resumes and cover letters to a specific job. Never fabricate facts.",
        prompt,
        cache_prefix,
        8000,
        compute_input_hash("tailor", model, jd, resume_text, cover_letter_text),
    )


def plan_match(conn: sqlite3.Connection, application: dict, model: str) -> TaskPlan:
    jd = application["job_description"] or ""
    stories = conn.execute("SELECT id, title, full_text FROM stories").fetchall()
    if not stories:
        raise HTTPException(status_code=400, detail="No stories in the library to match")
    story_list = [{"id": r["id"], "title": r["title"], "full_text": r["full_text"]} for r in stories]
    # Cache the stories library: identical across every application's match call.
    cache_prefix = f"STORIES:\n{json.dumps(story_list)}"
    prompt = (
        f"JOB DESCRIPTION:\n{jd}\n\n"
        "Rank which of the stories above best fit likely interview questions for "
        "this role.\n"
        'Return JSON: [{ "story_id":.., "relevance_score":.., "rationale":".." }, ...]'
    )
    return TaskPlan(
        "match",
        model,
        "You match STAR interview stories to a job description.",
        prompt,
        cache_prefix,
        2048,
        compute_input_hash("match", model, jd, story_list),
    )


def plan_task(conn: sqlite3.Connection, application: dict, task_type: str, settings: dict) -> TaskPlan:
    """Build the plan for a queued/bulk task from the app's stored documents."""
    if task_type == "score":
        return plan_score(application, application.get("resume_text") or "", settings["model_score"])
    if task_type == "tailor":
        return plan_tailor(
            application,
            application.get("resume_text") or "",
            application.get("cover_letter_text") or "",
            settings["model_tailor"],
        )
    if task_type == "match":
        return plan_match(conn, application, settings["model_match"])
    raise HTTPException(status_code=400, detail=f"Unknown task_type: {task_type}")


# --- Persist: write a parsed result to domain tables/files ---
def persist_score(conn: sqlite3.Connection, application: dict, data: dict):
    conn.execute(
        "UPDATE applications SET ats_score = ?, ats_notes = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (data.get("score"), data.get("summary"), application["id"]),
    )
    return data


def persist_tailor(conn: sqlite3.Connection, application: dict, data: dict):
    out_dir = get_db_path().parent / "generated" / str(application["id"])
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "resume.md").write_text(data.get("resume_md", ""), encoding="utf-8")
    (out_dir / "cover_letter.md").write_text(data.get("cover_letter_md", ""), encoding="utf-8")
    return data


def persist_match(conn: sqlite3.Connection, application: dict, data):
    matches = data if isinstance(data, list) else data.get("matches", [])
    conn.execute("DELETE FROM story_matches WHERE application_id = ?", (application["id"],))
    for m in matches:
        conn.execute(
            "INSERT INTO story_matches (application_id, story_id, relevance_score, rationale) "
            "VALUES (?, ?, ?, ?)",
            (application["id"], m.get("story_id"), m.get("relevance_score"), m.get("rationale")),
        )
    return matches


def persist_task(conn: sqlite3.Connection, application: dict, task_type: str, data):
    """Persist a parsed result; returns the normalized value to hand back."""
    if task_type == "score":
        return persist_score(conn, application, data)
    if task_type == "tailor":
        return persist_tailor(conn, application, data)
    if task_type == "match":
        return persist_match(conn, application, data)
    raise HTTPException(status_code=400, detail=f"Unknown task_type: {task_type}")


def _run_plan(conn: sqlite3.Connection, application: dict, plan: TaskPlan) -> AiResult:
    res = call_claude_json(
        plan.system, plan.prompt, plan.max_tokens, model=plan.model, cache_prefix=plan.cache_prefix
    )
    res.data = persist_task(conn, application, plan.task_type, res.data)
    res.input_hash = plan.input_hash
    return res


def run_score(conn: sqlite3.Connection, application: dict, resume_text: str, model: str) -> AiResult:
    return _run_plan(conn, application, plan_score(application, resume_text, model))


def run_tailor(
    conn: sqlite3.Connection, application: dict, resume_text: str, cover_letter_text: str, model: str
) -> AiResult:
    return _run_plan(conn, application, plan_tailor(application, resume_text, cover_letter_text, model))


def run_match(conn: sqlite3.Connection, application: dict, model: str) -> AiResult:
    return _run_plan(conn, application, plan_match(conn, application, model))


def run_task(conn: sqlite3.Connection, application: dict, task_type: str, settings: dict) -> AiResult:
    """Dispatch a single task synchronously using the app's stored documents.

    Used by the on-demand runner; the nightly bulk engine uses plan_task +
    persist_task directly against the Batches API.
    """
    return _run_plan(conn, application, plan_task(conn, application, task_type, settings))


@router.post("/score-resume")
def score_resume(payload: ScoreResumeIn, conn: sqlite3.Connection = Depends(get_conn)):
    application = _get_app(conn, payload.application_id)
    model = ensure_settings(conn)["model_score"]
    res = run_score(conn, application, payload.resume_text, model)
    record_job(conn, payload.application_id, "score", res)
    conn.commit()
    return res.data


@router.post("/tailor-documents")
def tailor_documents(payload: TailorIn, conn: sqlite3.Connection = Depends(get_conn)):
    application = _get_app(conn, payload.application_id)
    model = ensure_settings(conn)["model_tailor"]
    res = run_tailor(conn, application, payload.resume_text, payload.cover_letter_text, model)
    record_job(conn, payload.application_id, "tailor", res)
    conn.commit()
    return res.data


@router.post("/match-stories")
def match_stories(payload: MatchStoriesIn, conn: sqlite3.Connection = Depends(get_conn)):
    application = _get_app(conn, payload.application_id)
    model = ensure_settings(conn)["model_match"]
    res = run_match(conn, application, model)
    record_job(conn, payload.application_id, "match", res)
    conn.commit()
    return res.data
