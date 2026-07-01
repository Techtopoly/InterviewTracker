"""AI queue: enqueue, list, remove, and on-demand run-now."""


def _app(client, **over):
    body = {
        "company": "Acme",
        "position_title": "Engineer",
        "job_description": "Senior Python role",
        "resume_text": "I write Python.",
    }
    body.update(over)
    return client.post("/api/applications", json=body).json()


def test_enqueue_and_list(client):
    app = _app(client)
    r = client.post("/api/queue", json={"application_id": app["id"], "task_type": "score"})
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "queued"

    listed = client.get("/api/queue").json()
    assert len(listed) == 1
    assert listed[0]["task_type"] == "score"
    assert listed[0]["company"] == "Acme"  # joined application info


def test_enqueue_rejects_unknown_task_type(client):
    app = _app(client)
    r = client.post("/api/queue", json={"application_id": app["id"], "task_type": "bogus"})
    assert r.status_code == 400


def test_enqueue_score_requires_base_resume(client):
    app = _app(client, resume_text="")
    r = client.post("/api/queue", json={"application_id": app["id"], "task_type": "score"})
    assert r.status_code == 400
    # match doesn't need a resume, so it's allowed.
    r2 = client.post("/api/queue", json={"application_id": app["id"], "task_type": "match"})
    assert r2.status_code == 201


def test_enqueue_is_idempotent_per_task(client):
    app = _app(client)
    client.post("/api/queue", json={"application_id": app["id"], "task_type": "score"})
    dup = client.post("/api/queue", json={"application_id": app["id"], "task_type": "score"})
    assert dup.status_code == 409


def test_remove_from_queue(client):
    app = _app(client)
    job = client.post("/api/queue", json={"application_id": app["id"], "task_type": "score"}).json()
    r = client.delete(f"/api/queue/{job['id']}")
    assert r.status_code == 204
    assert client.get("/api/queue").json() == []


def test_remove_missing_job_404(client):
    assert client.delete("/api/queue/9999").status_code == 404


def test_run_now_executes_queued_jobs(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    import routes.ai as ai

    monkeypatch.setattr(
        ai,
        "call_claude_json",
        lambda *a, **k: ai.AiResult(
            data={"score": 88.0, "summary": "great"}, model=k.get("model", ""), cost_usd=0.002
        ),
    )

    app = _app(client)
    client.post("/api/queue", json={"application_id": app["id"], "task_type": "score"})

    r = client.post("/api/queue/run-now", json={"application_id": app["id"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ran"][0]["status"] == "done"
    assert body["total_cost_usd"] == 0.002

    # Job left the queue (now 'done'), and the score landed on the application.
    assert client.get("/api/queue").json() == []
    assert client.get(f"/api/applications/{app['id']}").json()["ats_score"] == 88.0


def test_run_now_with_empty_queue_400(client):
    app = _app(client)
    r = client.post("/api/queue/run-now", json={"application_id": app["id"]})
    assert r.status_code == 400


def test_run_now_records_failure_without_aborting(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    # A match job with no stories in the library fails at run time; run-now should
    # capture the failure rather than 500.
    app = _app(client)
    client.post("/api/queue", json={"application_id": app["id"], "task_type": "match"})
    r = client.post("/api/queue/run-now", json={"application_id": app["id"]})
    assert r.status_code == 200
    assert r.json()["ran"][0]["status"] == "failed"
