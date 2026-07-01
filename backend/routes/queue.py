"""AI work queue for the nightly bulk run, plus on-demand execution.

- Enqueue a (application, task) pair to be processed in the next bulk run.
- List / remove queued items.
- "Run now": pull an application's queued work and execute it immediately
  (synchronous, full price) instead of waiting for the discounted nightly batch.
"""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from db import get_conn
from models import EnqueueIn, RunNowIn
from routes.ai import TASK_TYPES, _get_app, run_task
from routes.settings import ensure_settings

router = APIRouter(prefix="/api/queue", tags=["queue"])


def _requires_resume(task_type: str) -> bool:
    return task_type in ("score", "tailor")


@router.get("")
def list_queue(
    application_id: int | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
):
    """List queued jobs (optionally for one application), newest first."""
    sql = (
        "SELECT j.id, j.application_id, j.task_type, j.status, j.created_at, "
        "a.company, a.position_title "
        "FROM ai_jobs j JOIN applications a ON a.id = j.application_id "
        "WHERE j.status = 'queued'"
    )
    params: list = []
    if application_id is not None:
        sql += " AND j.application_id = ?"
        params.append(application_id)
    sql += " ORDER BY j.id DESC"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


@router.post("", status_code=201)
def enqueue(payload: EnqueueIn, conn: sqlite3.Connection = Depends(get_conn)):
    if payload.task_type not in TASK_TYPES:
        raise HTTPException(status_code=400, detail=f"task_type must be one of {TASK_TYPES}")
    application = _get_app(conn, payload.application_id)

    if _requires_resume(payload.task_type) and not (application.get("resume_text") or "").strip():
        raise HTTPException(
            status_code=400,
            detail="Set a base resume on the application before queueing score/tailor.",
        )

    existing = conn.execute(
        "SELECT id FROM ai_jobs WHERE application_id = ? AND task_type = ? AND status = 'queued'",
        (payload.application_id, payload.task_type),
    ).fetchone()
    if existing:
        raise HTTPException(status_code=409, detail="This task is already queued for the application")

    cur = conn.execute(
        "INSERT INTO ai_jobs (application_id, task_type, status) VALUES (?, ?, 'queued')",
        (payload.application_id, payload.task_type),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM ai_jobs WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


@router.delete("/{job_id}", status_code=204)
def remove_from_queue(job_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    row = conn.execute("SELECT status FROM ai_jobs WHERE id = ?", (job_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if row["status"] != "queued":
        raise HTTPException(status_code=400, detail="Only queued jobs can be removed")
    conn.execute("DELETE FROM ai_jobs WHERE id = ?", (job_id,))
    conn.commit()
    return None


@router.post("/run-now")
def run_now(payload: RunNowIn, conn: sqlite3.Connection = Depends(get_conn)):
    """Execute all of an application's queued jobs immediately (synchronous)."""
    _get_app(conn, payload.application_id)  # 404 if missing
    settings = ensure_settings(conn)
    jobs = conn.execute(
        "SELECT * FROM ai_jobs WHERE application_id = ? AND status = 'queued' ORDER BY id",
        (payload.application_id,),
    ).fetchall()
    if not jobs:
        raise HTTPException(status_code=400, detail="No queued work for this application")

    ran: list[dict] = []
    total = 0.0
    for job in jobs:
        conn.execute("UPDATE ai_jobs SET status = 'running' WHERE id = ?", (job["id"],))
        application = _get_app(conn, job["application_id"])
        try:
            res = run_task(conn, application, job["task_type"], settings)
            conn.execute(
                "UPDATE ai_jobs SET status = 'done', model = ?, input_tokens = ?, "
                "output_tokens = ?, cost_usd = ?, input_hash = ?, error = NULL, "
                "completed_at = CURRENT_TIMESTAMP WHERE id = ?",
                (res.model, res.input_tokens, res.output_tokens, res.cost_usd, res.input_hash, job["id"]),
            )
            total += res.cost_usd or 0.0
            ran.append({"task_type": job["task_type"], "status": "done", "cost_usd": res.cost_usd})
        except HTTPException as e:
            conn.execute(
                "UPDATE ai_jobs SET status = 'failed', error = ?, completed_at = CURRENT_TIMESTAMP "
                "WHERE id = ?",
                (str(e.detail), job["id"]),
            )
            ran.append({"task_type": job["task_type"], "status": "failed", "error": str(e.detail)})
    conn.commit()
    return {"application_id": payload.application_id, "ran": ran, "total_cost_usd": round(total, 6)}
