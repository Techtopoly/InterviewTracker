"""Bulk-run trigger, history, and the cost/budget tracker."""

import sqlite3

from fastapi import APIRouter, Depends

import bulk
from db import get_conn

router = APIRouter(prefix="/api/bulk", tags=["bulk"])


@router.post("/run")
def trigger_bulk_run(conn: sqlite3.Connection = Depends(get_conn)):
    """Run the queue now via the Batches API (skips cleanly if nothing queued)."""
    return bulk.run_bulk_now(conn)


@router.get("/runs")
def list_bulk_runs(limit: int = 20, conn: sqlite3.Connection = Depends(get_conn)):
    rows = conn.execute(
        "SELECT * FROM bulk_runs ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/summary")
def bulk_summary(conn: sqlite3.Connection = Depends(get_conn)):
    """Cost tracker: spend vs budget, %-used, alerts, and last-run avg/app."""
    return bulk.cost_summary(conn)
