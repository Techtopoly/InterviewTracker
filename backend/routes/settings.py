"""Single-row app settings: bulk-run frequency, budget, and per-task models.

The row is created lazily with cost-smart defaults (cheap Haiku for scoring and
story-matching, Opus for tailoring) the first time it's read.
"""

import sqlite3
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException

from db import get_conn
from models import BlackoutDateCreate, SettingsOut, SettingsUpdate
from routes._helpers import build_insert, build_update, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/settings", tags=["settings"])

DEFAULTS = {
    "bulk_frequency_days": 1,
    "budget_usd": 0.0,
    "model_score": "claude-haiku-4-5-20251001",
    "model_match": "claude-haiku-4-5-20251001",
    "model_tailor": "claude-opus-4-8",
    "work_start_hour": 9,
    "work_end_hour": 18,
}


def ensure_settings(conn: sqlite3.Connection) -> dict:
    """Return the settings row, creating it with defaults if absent."""
    row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
    if row is None:
        # Schedule the first bulk run one frequency-window out so the scheduler
        # doesn't fire immediately on first boot.
        next_run = datetime.now() + timedelta(days=DEFAULTS["bulk_frequency_days"])
        conn.execute(
            "INSERT INTO settings "
            "(id, bulk_frequency_days, next_run_at, budget_usd, model_score, model_match, model_tailor, "
            "work_start_hour, work_end_hour) "
            "VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                DEFAULTS["bulk_frequency_days"],
                next_run.isoformat(timespec="seconds"),
                DEFAULTS["budget_usd"],
                DEFAULTS["model_score"],
                DEFAULTS["model_match"],
                DEFAULTS["model_tailor"],
                DEFAULTS["work_start_hour"],
                DEFAULTS["work_end_hour"],
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
    return dict(row)


@router.get("", response_model=SettingsOut)
def get_settings(conn: sqlite3.Connection = Depends(get_conn)):
    return ensure_settings(conn)


@router.patch("", response_model=SettingsOut)
def update_settings(payload: SettingsUpdate, conn: sqlite3.Connection = Depends(get_conn)):
    ensure_settings(conn)
    fields = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
    if fields:
        sql, vals = build_update("settings", fields)
        conn.execute(sql, [*vals, 1])
        conn.commit()
    row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
    return dict(row)


# --- Blackout dates: full-day scheduling unavailability (holidays, PTO, etc.) ---
@router.get("/blackout-dates")
def list_blackout_dates(conn: sqlite3.Connection = Depends(get_conn)):
    rows = conn.execute("SELECT * FROM blackout_dates ORDER BY date").fetchall()
    return rows_to_list(rows)


@router.post("/blackout-dates", status_code=201)
def add_blackout_date(payload: BlackoutDateCreate, conn: sqlite3.Connection = Depends(get_conn)):
    existing = conn.execute(
        "SELECT id FROM blackout_dates WHERE date = ?", (payload.date,)
    ).fetchone()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Date already blacked out")
    fields = payload.model_dump(exclude_unset=True)
    sql, values = build_insert("blackout_dates", fields)
    cur = conn.execute(sql, values)
    conn.commit()
    row = conn.execute("SELECT * FROM blackout_dates WHERE id = ?", (cur.lastrowid,)).fetchone()
    return row_to_dict(row)


@router.delete("/blackout-dates/{blackout_id}", status_code=204)
def delete_blackout_date(blackout_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    row = conn.execute("SELECT id FROM blackout_dates WHERE id = ?", (blackout_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Blackout date not found")
    conn.execute("DELETE FROM blackout_dates WHERE id = ?", (blackout_id,))
    conn.commit()
    return None
