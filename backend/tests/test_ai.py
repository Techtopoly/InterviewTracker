"""AI route tests. The Anthropic call is mocked via routes.ai.call_claude_json,
so these run without network access or a real API key.
"""


def _make_app(client, jd="Senior Python role, Kubernetes a plus"):
    return client.post(
        "/api/applications",
        json={"company": "Acme", "position_title": "Engineer", "job_description": jd},
    ).json()


def test_score_resume_writes_ats_fields(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    import routes.ai as ai

    monkeypatch.setattr(
        ai,
        "call_claude_json",
        lambda *a, **k: ai.AiResult(
            data={
                "score": 82.0,
                "matched_keywords": ["python"],
                "missing_keywords": ["kubernetes"],
                "summary": "Strong Python match; add k8s.",
            },
            model=k.get("model", ""),
            cost_usd=0.0011,
        ),
    )

    app = _make_app(client)
    resp = client.post(
        "/api/ai/score-resume",
        json={"application_id": app["id"], "resume_text": "I write Python."},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["score"] == 82.0

    detail = client.get(f"/api/applications/{app['id']}").json()
    assert detail["ats_score"] == 82.0
    assert detail["ats_notes"] == "Strong Python match; add k8s."


def test_score_resume_requires_job_description(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    app = _make_app(client, jd="")
    resp = client.post(
        "/api/ai/score-resume",
        json={"application_id": app["id"], "resume_text": "x"},
    )
    assert resp.status_code == 400


def test_tailor_documents_writes_files(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    import routes.ai as ai
    from db import get_db_path

    monkeypatch.setattr(
        ai,
        "call_claude_json",
        lambda *a, **k: ai.AiResult(
            data={"resume_md": "# Tailored Resume", "cover_letter_md": "Dear team,"},
            model=k.get("model", ""),
        ),
    )

    app = _make_app(client)
    resp = client.post(
        "/api/ai/tailor-documents",
        json={"application_id": app["id"], "resume_text": "r", "cover_letter_text": "c"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["resume_md"] == "# Tailored Resume"

    out = get_db_path().parent / "generated" / str(app["id"])
    assert (out / "resume.md").read_text(encoding="utf-8") == "# Tailored Resume"
    assert (out / "cover_letter.md").read_text(encoding="utf-8") == "Dear team,"


def test_match_stories_writes_matches(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    story = client.post("/api/stories", json={"title": "Led migration", "full_text": "STAR..."}).json()
    app = _make_app(client)

    import routes.ai as ai

    monkeypatch.setattr(
        ai,
        "call_claude_json",
        lambda *a, **k: ai.AiResult(
            data=[
                {"story_id": story["id"], "relevance_score": 91.0, "rationale": "Directly relevant."}
            ],
            model=k.get("model", ""),
        ),
    )

    resp = client.post("/api/ai/match-stories", json={"application_id": app["id"]})
    assert resp.status_code == 200, resp.text
    assert resp.json()[0]["relevance_score"] == 91.0

    detail = client.get(f"/api/applications/{app['id']}").json()
    assert len(detail["story_matches"]) == 1
    assert detail["story_matches"][0]["rationale"] == "Directly relevant."


def test_match_stories_requires_a_story(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    app = _make_app(client)
    resp = client.post("/api/ai/match-stories", json={"application_id": app["id"]})
    assert resp.status_code == 400


def test_score_uses_configured_model_and_records_cost(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    import routes.ai as ai
    from db import connect

    # Point scoring at a specific model via settings.
    client.patch("/api/settings", json={"model_score": "claude-sonnet-5"})

    captured = {}

    def fake(system, prompt, max_tokens, *, model, cache_prefix=None):
        captured["model"] = model
        captured["cache_prefix"] = cache_prefix
        return ai.AiResult(data={"score": 70.0, "summary": "ok"}, model=model, cost_usd=0.0025)

    monkeypatch.setattr(ai, "call_claude_json", fake)

    app = _make_app(client)
    resp = client.post(
        "/api/ai/score-resume",
        json={"application_id": app["id"], "resume_text": "Python and k8s."},
    )
    assert resp.status_code == 200, resp.text
    # The endpoint pulled the model from settings...
    assert captured["model"] == "claude-sonnet-5"
    # ...and cached the big JD+resume prefix.
    assert "JOB DESCRIPTION" in captured["cache_prefix"]

    conn = connect()
    try:
        row = conn.execute(
            "SELECT task_type, model, cost_usd, status, input_hash FROM ai_jobs "
            "WHERE application_id = ?",
            (app["id"],),
        ).fetchone()
    finally:
        conn.close()
    assert row["task_type"] == "score"
    assert row["model"] == "claude-sonnet-5"
    assert row["cost_usd"] == 0.0025
    assert row["status"] == "done"
    assert row["input_hash"]  # a hash was stored for future dedup


def test_ai_not_configured_returns_503(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    app = _make_app(client)
    resp = client.post(
        "/api/ai/score-resume",
        json={"application_id": app["id"], "resume_text": "r"},
    )
    assert resp.status_code == 503
