"""CRUD for job applications, plus detail with nested rounds + story matches."""

import sqlite3
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from db import get_conn
from models import ApplicationCreate, ApplicationUpdate
from routes._helpers import build_insert, build_update, row_to_dict, rows_to_list
from tz_utils import PACIFIC, parse_as_pacific

router = APIRouter(prefix="/api/applications", tags=["applications"])


def _get_application(conn: sqlite3.Connection, app_id: int):
    row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return row_to_dict(row)


def _upcoming_by_application(conn: sqlite3.Connection) -> dict:
    """Soonest future interview_rounds.scheduled_at per application.

    Computed in Python, not SQL: scheduled_at values may be offset-bearing
    Pacific ISO strings (from a scheduling confirm) or naive `datetime-local`
    strings (typed by hand), which don't compare correctly as raw SQL text.
    """
    rows = conn.execute(
        "SELECT application_id, scheduled_at FROM interview_rounds WHERE scheduled_at IS NOT NULL"
    ).fetchall()
    now = datetime.now(PACIFIC)
    best: dict = {}
    for r in rows:
        try:
            dt = parse_as_pacific(r["scheduled_at"])
        except ValueError:
            continue
        if dt < now:
            continue
        if r["application_id"] not in best or dt < best[r["application_id"]]:
            best[r["application_id"]] = dt
    return {app_id: dt.isoformat() for app_id, dt in best.items()}


@router.get("")
def list_applications(
    status: Optional[str] = Query(default=None),
    conn: sqlite3.Connection = Depends(get_conn),
):
    if status:
        rows = conn.execute(
            "SELECT * FROM applications WHERE status = ? ORDER BY updated_at DESC",
            (status,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM applications ORDER BY updated_at DESC"
        ).fetchall()
    apps = rows_to_list(rows)
    upcoming = _upcoming_by_application(conn)
    for app in apps:
        app["upcoming_interview"] = upcoming.get(app["id"])
    return apps


@router.post("", status_code=201)
def create_application(
    payload: ApplicationCreate,
    conn: sqlite3.Connection = Depends(get_conn),
):
    fields = payload.model_dump(exclude_unset=True)
    sql, values = build_insert("applications", fields)
    cur = conn.execute(sql, values)
    conn.commit()
    return _get_application(conn, cur.lastrowid)


@router.get("/{app_id}")
def get_application_detail(
    app_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
):
    application = _get_application(conn, app_id)
    rounds = conn.execute(
        "SELECT * FROM interview_rounds WHERE application_id = ? ORDER BY phase_number",
        (app_id,),
    ).fetchall()
    matches = conn.execute(
        "SELECT * FROM story_matches WHERE application_id = ? ORDER BY relevance_score DESC",
        (app_id,),
    ).fetchall()
    application["rounds"] = rows_to_list(rounds)
    application["story_matches"] = rows_to_list(matches)
    return application


@router.patch("/{app_id}")
def update_application(
    app_id: int,
    payload: ApplicationUpdate,
    conn: sqlite3.Connection = Depends(get_conn),
):
    _get_application(conn, app_id)  # 404 if missing
    fields = payload.model_dump(exclude_unset=True)
    if fields:
        sql, values = build_update("applications", fields, touch_updated=True)
        conn.execute(sql, values + [app_id])
        conn.commit()
    return _get_application(conn, app_id)


@router.delete("/{app_id}", status_code=204)
def delete_application(
    app_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
):
    _get_application(conn, app_id)  # 404 if missing
    conn.execute("DELETE FROM applications WHERE id = ?", (app_id,))
    conn.commit()
    return None
