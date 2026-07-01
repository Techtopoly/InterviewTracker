"""Dedup helpers: deterministic input hashing + already_done lookup."""

from db import connect
from routes.ai import already_done, compute_input_hash


def test_input_hash_is_deterministic_and_sensitive():
    a = compute_input_hash("score", "claude-haiku-4-5-20251001", "JD text", "resume text")
    b = compute_input_hash("score", "claude-haiku-4-5-20251001", "JD text", "resume text")
    assert a == b

    # Changing any part (inputs OR model) changes the hash.
    assert a != compute_input_hash("score", "claude-haiku-4-5-20251001", "JD text", "different")
    assert a != compute_input_hash("score", "claude-opus-4-8", "JD text", "resume text")
    assert a != compute_input_hash("match", "claude-haiku-4-5-20251001", "JD text", "resume text")


def test_input_hash_handles_structured_parts():
    stories = [{"id": 1, "title": "x"}, {"id": 2, "title": "y"}]
    # Same content, same hash (json dumped with sorted keys).
    assert compute_input_hash("match", "m", "jd", stories) == compute_input_hash(
        "match", "m", "jd", [{"id": 1, "title": "x"}, {"id": 2, "title": "y"}]
    )


def test_already_done_reflects_recorded_jobs(client):
    # A fresh app with no jobs is not "done".
    app = client.post(
        "/api/applications", json={"company": "C", "position_title": "P"}
    ).json()
    h = compute_input_hash("score", "m", "jd", "resume")

    conn = connect()
    try:
        assert already_done(conn, app["id"], "score", h) is False
        conn.execute(
            "INSERT INTO ai_jobs (application_id, task_type, status, input_hash) "
            "VALUES (?, 'score', 'done', ?)",
            (app["id"], h),
        )
        conn.commit()
        assert already_done(conn, app["id"], "score", h) is True
        # A different hash (inputs changed) is not considered done.
        assert already_done(conn, app["id"], "score", "otherhash") is False
    finally:
        conn.close()
