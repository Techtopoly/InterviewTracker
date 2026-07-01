"""Nightly bulk run engine.

Processes the AI queue through the **Message Batches API** (50% cheaper than
synchronous calls). The flow is deliberately two-phase so a request never blocks
on the batch (which can take up to 24h):

- ``start_bulk_run`` — dedup unchanged work, skip when nothing runnable, submit
  the batch, mark jobs ``running``, and advance the schedule.
- ``finalize_bulk_run`` — once the batch has ended, persist each result, cost it
  at the batch rate, and roll up the run summary + budget alerts.

``run_bulk_now`` chains both for a manual trigger; ``poll_running_runs`` is what
the scheduler calls to finalize batches that have since ended.

The Anthropic SDK is only touched inside the seam functions
(``submit_batch`` / ``batch_ended`` / ``fetch_batch_results``) so the engine is
fully testable without network access or a key.
"""

import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import HTTPException

from pricing import compute_cost
from routes.ai import (
    already_done,
    build_content,
    parse_json_response,
    persist_task,
    plan_task,
)

THRESHOLDS = (20, 50, 80)  # budget %-used alert levels


# --- Anthropic Batches seams (mocked in tests) ---
@dataclass
class BatchResult:
    custom_id: str
    ok: bool
    text: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    error: str = ""


def _client():
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="ANTHROPIC_API_KEY not configured")
    import anthropic

    return anthropic.Anthropic(api_key=api_key)


def submit_batch(requests: list[dict]) -> str:
    return _client().messages.batches.create(requests=requests).id


def batch_ended(batch_id: str) -> bool:
    batch = _client().messages.batches.retrieve(batch_id)
    return getattr(batch, "processing_status", None) == "ended"


def fetch_batch_results(batch_id: str) -> list[BatchResult]:
    out: list[BatchResult] = []
    for entry in _client().messages.batches.results(batch_id):
        result = entry.result
        if getattr(result, "type", None) == "succeeded":
            msg = result.message
            text = "".join(
                getattr(b, "text", "") for b in msg.content if getattr(b, "type", None) == "text"
            )
            u = getattr(msg, "usage", None)
            out.append(
                BatchResult(
                    entry.custom_id,
                    True,
                    text,
                    getattr(u, "input_tokens", 0) or 0,
                    getattr(u, "output_tokens", 0) or 0,
                    getattr(u, "cache_read_input_tokens", 0) or 0,
                    getattr(u, "cache_creation_input_tokens", 0) or 0,
                )
            )
        else:
            out.append(BatchResult(entry.custom_id, False, error=str(getattr(result, "type", "errored"))))
    return out


# --- Helpers ---
def _load_settings(conn: sqlite3.Connection) -> dict:
    from routes.settings import ensure_settings

    return ensure_settings(conn)


def _app(conn: sqlite3.Connection, app_id: int):
    row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    return dict(row) if row else None


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _advance_next_run(conn: sqlite3.Connection, settings: dict, now: datetime) -> None:
    freq = max(1, int(settings.get("bulk_frequency_days") or 1))
    conn.execute(
        "UPDATE settings SET last_run_at = ?, next_run_at = ? WHERE id = 1",
        (_iso(now), _iso(now + timedelta(days=freq))),
    )


def gather_runnable(conn: sqlite3.Connection, settings: dict):
    """Partition queued jobs into (runnable, skipped, failed).

    - runnable: list of (job, plan) — inputs changed, ready to submit.
    - skipped:  list of job — inputs unchanged since a prior successful run.
    - failed:   list of (job, error) — can't be planned (e.g. no stories/JD).
    """
    jobs = conn.execute("SELECT * FROM ai_jobs WHERE status = 'queued' ORDER BY id").fetchall()
    runnable, skipped, failed = [], [], []
    for j in jobs:
        job = dict(j)
        app = _app(conn, job["application_id"])
        if app is None:
            failed.append((job, "Application no longer exists"))
            continue
        try:
            plan = plan_task(conn, app, job["task_type"], settings)
        except HTTPException as e:
            failed.append((job, str(e.detail)))
            continue
        if already_done(conn, job["application_id"], job["task_type"], plan.input_hash):
            skipped.append(job)
        else:
            runnable.append((job, plan))
    return runnable, skipped, failed


def _mark_nonrunnable(conn: sqlite3.Connection, run_id: int, skipped: list, failed: list) -> None:
    for job in skipped:
        conn.execute(
            "UPDATE ai_jobs SET status = 'skipped', bulk_run_id = ?, cost_usd = 0, "
            "completed_at = CURRENT_TIMESTAMP WHERE id = ?",
            (run_id, job["id"]),
        )
    for job, err in failed:
        conn.execute(
            "UPDATE ai_jobs SET status = 'failed', bulk_run_id = ?, error = ?, "
            "completed_at = CURRENT_TIMESTAMP WHERE id = ?",
            (run_id, err, job["id"]),
        )


def start_bulk_run(conn: sqlite3.Connection, *, now: datetime | None = None) -> dict:
    """Submit the queue as a batch. Skips (no charge) when nothing is runnable."""
    now = now or datetime.now()
    settings = _load_settings(conn)
    runnable, skipped, failed = gather_runnable(conn, settings)

    if not runnable:
        note = "Queue empty" if not (skipped or failed) else "No runnable jobs (all skipped/failed)"
        cur = conn.execute(
            "INSERT INTO bulk_runs (status, finished_at, job_count, note) VALUES ('skipped', ?, 0, ?)",
            (_iso(now), note),
        )
        run_id = cur.lastrowid
        _mark_nonrunnable(conn, run_id, skipped, failed)
        _advance_next_run(conn, settings, now)
        conn.commit()
        return {
            "bulk_run_id": run_id,
            "status": "skipped",
            "submitted": 0,
            "skipped": len(skipped),
            "failed": len(failed),
            "note": note,
        }

    cur = conn.execute("INSERT INTO bulk_runs (status) VALUES ('running')")
    run_id = cur.lastrowid
    _mark_nonrunnable(conn, run_id, skipped, failed)

    requests = [
        {
            "custom_id": str(job["id"]),
            "params": {
                "model": plan.model,
                "max_tokens": plan.max_tokens,
                "system": plan.system,
                "messages": [{"role": "user", "content": build_content(plan.cache_prefix, plan.prompt)}],
            },
        }
        for job, plan in runnable
    ]
    batch_id = submit_batch(requests)

    for job, plan in runnable:
        conn.execute(
            "UPDATE ai_jobs SET status = 'running', batch_id = ?, bulk_run_id = ?, model = ?, "
            "input_hash = ? WHERE id = ?",
            (batch_id, run_id, plan.model, plan.input_hash, job["id"]),
        )
    _advance_next_run(conn, settings, now)
    conn.commit()
    return {
        "bulk_run_id": run_id,
        "status": "running",
        "batch_id": batch_id,
        "submitted": len(runnable),
        "skipped": len(skipped),
        "failed": len(failed),
    }


def _close_run(conn: sqlite3.Connection, run_id: int, now: datetime) -> dict:
    rows = conn.execute(
        "SELECT application_id, cost_usd, status FROM ai_jobs WHERE bulk_run_id = ?", (run_id,)
    ).fetchall()
    done = [r for r in rows if r["status"] == "done"]
    total = round(sum((r["cost_usd"] or 0) for r in done), 6)
    apps = {r["application_id"] for r in done}
    avg = round(total / len(apps), 6) if apps else 0.0
    conn.execute(
        "UPDATE bulk_runs SET status = 'done', finished_at = ?, job_count = ?, "
        "total_cost_usd = ?, avg_cost_per_app = ? WHERE id = ?",
        (_iso(now), len(done), total, avg, run_id),
    )
    conn.commit()
    summary = cost_summary(conn)
    return {
        "bulk_run_id": run_id,
        "status": "done",
        "job_count": len(done),
        "total_cost_usd": total,
        "avg_cost_per_app": avg,
        "percent_used": summary["percent_used"],
        "alert_level": summary["alert_level"],
        "thresholds_crossed": summary["thresholds_crossed"],
    }


def finalize_bulk_run(conn: sqlite3.Connection, run_id: int, *, now: datetime | None = None) -> dict:
    """Persist batch results once ended; returns run status (still 'running' if not)."""
    now = now or datetime.now()
    run = conn.execute("SELECT * FROM bulk_runs WHERE id = ?", (run_id,)).fetchone()
    if run is None:
        raise HTTPException(status_code=404, detail="Bulk run not found")
    if run["status"] != "running":
        return {"bulk_run_id": run_id, "status": run["status"]}

    running = conn.execute(
        "SELECT * FROM ai_jobs WHERE bulk_run_id = ? AND status = 'running'", (run_id,)
    ).fetchall()
    if not running:
        return _close_run(conn, run_id, now)

    batch_id = running[0]["batch_id"]
    if not batch_ended(batch_id):
        return {"bulk_run_id": run_id, "status": "running"}

    results = {r.custom_id: r for r in fetch_batch_results(batch_id)}
    for j in running:
        job = dict(j)
        r = results.get(str(job["id"]))
        app = _app(conn, job["application_id"])
        if r is None or not r.ok or app is None:
            conn.execute(
                "UPDATE ai_jobs SET status = 'failed', error = ?, completed_at = CURRENT_TIMESTAMP "
                "WHERE id = ?",
                ((r.error if r else "No batch result") if app else "Application removed", job["id"]),
            )
            continue
        try:
            data = parse_json_response(r.text)
            persist_task(conn, app, job["task_type"], data)
            cost = compute_cost(
                job["model"],
                r.input_tokens,
                r.output_tokens,
                batch=True,
                cache_read_tokens=r.cache_read_tokens,
                cache_write_tokens=r.cache_write_tokens,
            )
            conn.execute(
                "UPDATE ai_jobs SET status = 'done', input_tokens = ?, output_tokens = ?, "
                "cost_usd = ?, error = NULL, completed_at = CURRENT_TIMESTAMP WHERE id = ?",
                (r.input_tokens, r.output_tokens, cost, job["id"]),
            )
        except HTTPException as e:
            conn.execute(
                "UPDATE ai_jobs SET status = 'failed', error = ?, completed_at = CURRENT_TIMESTAMP "
                "WHERE id = ?",
                (str(e.detail), job["id"]),
            )
    return _close_run(conn, run_id, now)


def run_bulk_now(conn: sqlite3.Connection, *, now: datetime | None = None) -> dict:
    """Manual trigger: start a run and finalize immediately if the batch is done."""
    now = now or datetime.now()
    started = start_bulk_run(conn, now=now)
    if started["status"] == "running":
        fin = finalize_bulk_run(conn, started["bulk_run_id"], now=now)
        return {**started, **fin}
    return started


def poll_running_runs(conn: sqlite3.Connection, *, now: datetime | None = None) -> list[dict]:
    """Finalize any running bulk runs whose batch has ended (scheduler poll)."""
    now = now or datetime.now()
    ids = [
        r["id"]
        for r in conn.execute("SELECT id FROM bulk_runs WHERE status = 'running'").fetchall()
    ]
    return [finalize_bulk_run(conn, rid, now=now) for rid in ids]


def cost_summary(conn: sqlite3.Connection) -> dict:
    """Spend vs budget, %-used, crossed alert thresholds, and last-run avg/app."""
    settings = _load_settings(conn)
    budget = settings.get("budget_usd") or 0
    spend = round(
        conn.execute("SELECT COALESCE(SUM(cost_usd), 0) AS s FROM ai_jobs WHERE status = 'done'")
        .fetchone()["s"]
        or 0,
        6,
    )
    last = conn.execute(
        "SELECT * FROM bulk_runs WHERE status = 'done' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    percent = round(spend / budget * 100, 2) if budget and budget > 0 else None
    crossed = [t for t in THRESHOLDS if percent is not None and percent >= t]
    return {
        "spend_usd": spend,
        "budget_usd": budget,
        "percent_used": percent,
        "thresholds_crossed": crossed,
        "alert_level": max(crossed) if crossed else 0,
        "last_run_avg_cost_per_app": (last["avg_cost_per_app"] if last else None),
        "last_run_id": (last["id"] if last else None),
    }
