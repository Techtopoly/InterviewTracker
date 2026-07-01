"""CRUD for the STAR story bank."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from db import get_conn
from models import StoryCreate, StoryUpdate
from routes._helpers import build_insert, build_update, row_to_dict, rows_to_list

router = APIRouter(prefix="/api/stories", tags=["stories"])


def _get_story(conn: sqlite3.Connection, story_id: int):
    row = conn.execute("SELECT * FROM stories WHERE id = ?", (story_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Story not found")
    return row_to_dict(row)


@router.get("")
def list_stories(conn: sqlite3.Connection = Depends(get_conn)):
    rows = conn.execute("SELECT * FROM stories ORDER BY created_at DESC").fetchall()
    return rows_to_list(rows)


@router.post("", status_code=201)
def create_story(
    payload: StoryCreate,
    conn: sqlite3.Connection = Depends(get_conn),
):
    fields = payload.model_dump(exclude_unset=True)
    sql, values = build_insert("stories", fields)
    cur = conn.execute(sql, values)
    conn.commit()
    return _get_story(conn, cur.lastrowid)


@router.patch("/{story_id}")
def update_story(
    story_id: int,
    payload: StoryUpdate,
    conn: sqlite3.Connection = Depends(get_conn),
):
    _get_story(conn, story_id)  # 404 if missing
    fields = payload.model_dump(exclude_unset=True)
    if fields:
        sql, values = build_update("stories", fields)
        conn.execute(sql, values + [story_id])
        conn.commit()
    return _get_story(conn, story_id)


@router.delete("/{story_id}", status_code=204)
def delete_story(
    story_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
):
    _get_story(conn, story_id)  # 404 if missing
    conn.execute("DELETE FROM stories WHERE id = ?", (story_id,))
    conn.commit()
    return None
