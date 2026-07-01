"""Nightly bulk engine: batch submit/finalize, skip-empty, dedup, budget alerts.

The Anthropic Batches seams (submit/ended/results) are monkeypatched so the
engine runs end-to-end without network access or a key.
"""

import json

import bulk


def _app(client, company="Acme", jd="Senior Python role"):
    return client.post(
        "/api/applications",
        json={
            "company": company,
            "position_title": "Engineer",
            "job_description": jd,
            "resume_text": "I write Python.",
        },
    ).json()


def _mock_batch(monkeypatch, payload, *, usage=(1000, 200)):
    """Wire the batch seams: capture submitted custom_ids, return `payload` JSON
    (a dict) as each job's result with the given (input, output) token usage."""
    state = {"custom_ids": []}

    def fake_submit(requests):
        state["custom_ids"] = [r["custom_id"] for r in requests]
        return "batch_test"

    def fake_ended(batch_id):
        return True

    def fake_results(batch_id):
        return [
            bulk.BatchResult(
                custom_id=cid,
                ok=True,
                text=json.dumps(payload),
                input_tokens=usage[0],
                output_tokens=usage[1],
            )
            for cid in state["custom_ids"]
        ]

    monkeypatch.setattr(bulk, "submit_batch", fake_submit)
    monkeypatch.setattr(bulk, "batch_ended", fake_ended)
    monkeypatch.setattr(bulk, "fetch_batch_results", fake_results)
    return state


def test_run_bulk_now_processes_queue_at_batch_rate(client, monkeypatch):
    _mock_batch(monkeypatch, {"score": 75.0, "summary": "ok"})
    a1 = _app(client, "Acme")
    a2 = _app(client, "Globex")
    client.post("/api/queue", json={"application_id": a1["id"], "task_type": "score"})
    client.post("/api/queue", json={"application_id": a2["id"], "task_type": "score"})

    r = client.post("/api/bulk/run")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "done"
    assert body["job_count"] == 2

    # Haiku (1/5 per Mtok) on 1000 in + 200 out, halved for batch:
    # (1000*1 + 200*5)/1e6 * 0.5 = 0.001 per job.
    assert body["total_cost_usd"] == 0.002
    assert body["avg_cost_per_app"] == 0.001

    # Results landed on both applications; queue drained.
    assert client.get(f"/api/applications/{a1['id']}").json()["ats_score"] == 75.0
    assert client.get("/api/queue").json() == []


def test_skip_when_queue_empty(client, monkeypatch):
    called = {"submit": False}
    monkeypatch.setattr(bulk, "submit_batch", lambda reqs: called.__setitem__("submit", True) or "x")

    r = client.post("/api/bulk/run")
    assert r.status_code == 200
    assert r.json()["status"] == "skipped"
    assert called["submit"] is False  # no batch submitted, no spend

    runs = client.get("/api/bulk/runs").json()
    assert runs[0]["status"] == "skipped"


def test_dedup_skips_unchanged_work(client, monkeypatch):
    _mock_batch(monkeypatch, {"score": 60.0, "summary": "ok"})
    app = _app(client)
    client.post("/api/queue", json={"application_id": app["id"], "task_type": "score"})
    first = client.post("/api/bulk/run").json()
    assert first["status"] == "done"

    # Re-queue the identical task; inputs unchanged -> the second run skips it.
    client.post("/api/queue", json={"application_id": app["id"], "task_type": "score"})
    second = client.post("/api/bulk/run").json()
    assert second["status"] == "skipped"

    from db import connect

    conn = connect()
    try:
        statuses = [
            r["status"]
            for r in conn.execute(
                "SELECT status FROM ai_jobs WHERE application_id = ? ORDER BY id", (app["id"],)
            ).fetchall()
        ]
    finally:
        conn.close()
    assert statuses == ["done", "skipped"]


def test_budget_alerts_cross_thresholds(client, monkeypatch):
    _mock_batch(monkeypatch, {"score": 80.0, "summary": "ok"})
    # Budget of $0.004 with two $0.001 jobs => 50% used -> crosses 20 and 50.
    client.patch("/api/settings", json={"budget_usd": 0.004})
    a1 = _app(client, "Acme")
    a2 = _app(client, "Globex")
    client.post("/api/queue", json={"application_id": a1["id"], "task_type": "score"})
    client.post("/api/queue", json={"application_id": a2["id"], "task_type": "score"})
    client.post("/api/bulk/run")

    summary = client.get("/api/bulk/summary").json()
    assert summary["spend_usd"] == 0.002
    assert summary["percent_used"] == 50.0
    assert summary["thresholds_crossed"] == [20, 50]
    assert summary["alert_level"] == 50
    assert summary["last_run_avg_cost_per_app"] == 0.001


def test_summary_without_budget_has_no_percent(client):
    s = client.get("/api/bulk/summary").json()
    assert s["budget_usd"] == 0
    assert s["percent_used"] is None
    assert s["alert_level"] == 0


def test_unrunnable_job_is_marked_failed_not_fatal(client, monkeypatch):
    # A match job with an empty stories library can't be planned -> failed,
    # and with nothing else runnable the run is skipped (no batch submitted).
    monkeypatch.setattr(bulk, "submit_batch", lambda reqs: "should-not-be-called")
    app = _app(client)
    client.post("/api/queue", json={"application_id": app["id"], "task_type": "match"})
    r = client.post("/api/bulk/run").json()
    assert r["status"] == "skipped"
    assert r["failed"] == 1
