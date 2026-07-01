"""Interview rounds: add to an application, update, delete."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from db import get_conn
from models import RoundCreate, RoundUpdate
from routes._helpers import build_insert, build_update, row_to_dict

router = APIRouter(tags=["rounds"])


def _get_round(conn: sqlite3.Connection, round_id: int):
    row = conn.execute("SELECT * FROM interview_rounds WHERE id = ?", (round_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Round not found")
    return row_to_dict(row)


@router.post("/api/applications/{app_id}/rounds", status_code=201)
def add_round(
    app_id: int,
    payload: RoundCreate,
    conn: sqlite3.Connection = Depends(get_conn),
):
    app_row = conn.execute("SELECT id FROM applications WHERE id = ?", (app_id,)).fetchone()
    if app_row is None:
        raise HTTPException(status_code=404, detail="Application not found")
    fields = payload.model_dump(exclude_unset=True)
    fields["application_id"] = app_id
    sql, values = build_insert("interview_rounds", fields)
    cur = conn.execute(sql, values)
    conn.commit()
    return _get_round(conn, cur.lastrowid)


@router.patch("/api/rounds/{round_id}")
def update_round(
    round_id: int,
    payload: RoundUpdate,
    conn: sqlite3.Connection = Depends(get_conn),
):
    _get_round(conn, round_id)  # 404 if missing
    fields = payload.model_dump(exclude_unset=True)
    if fields:
        sql, values = build_update("interview_rounds", fields)
        conn.execute(sql, values + [round_id])
        conn.commit()
    return _get_round(conn, round_id)


@router.delete("/api/rounds/{round_id}", status_code=204)
def delete_round(
    round_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
):
    _get_round(conn, round_id)  # 404 if missing
    conn.execute("DELETE FROM interview_rounds WHERE id = ?", (round_id,))
    conn.commit()
    return None
