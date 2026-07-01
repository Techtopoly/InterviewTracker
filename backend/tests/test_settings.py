"""Settings endpoint: lazy defaults + partial update."""


def test_get_settings_returns_cost_smart_defaults(client):
    r = client.get("/api/settings")
    assert r.status_code == 200
    body = r.json()
    assert body["bulk_frequency_days"] == 1
    assert body["budget_usd"] == 0
    # Cheap models on the low-stakes tasks, Opus for tailoring.
    assert body["model_score"] == "claude-haiku-4-5-20251001"
    assert body["model_match"] == "claude-haiku-4-5-20251001"
    assert body["model_tailor"] == "claude-opus-4-8"
    # The first bulk run is scheduled one frequency-window out (not immediate).
    assert body["next_run_at"] is not None
    # Global scheduling window defaults.
    assert body["work_start_hour"] == 9
    assert body["work_end_hour"] == 18


def test_patch_settings_updates_only_given_fields(client):
    client.get("/api/settings")  # materialize the row
    r = client.patch("/api/settings", json={"bulk_frequency_days": 3, "budget_usd": 25.0})
    assert r.status_code == 200
    body = r.json()
    assert body["bulk_frequency_days"] == 3
    assert body["budget_usd"] == 25.0
    # Untouched fields keep their defaults.
    assert body["model_tailor"] == "claude-opus-4-8"


def test_patch_settings_persists(client):
    client.patch("/api/settings", json={"model_score": "claude-sonnet-5"})
    r = client.get("/api/settings")
    assert r.json()["model_score"] == "claude-sonnet-5"


def test_patch_settings_updates_work_hours(client):
    client.get("/api/settings")
    r = client.patch("/api/settings", json={"work_start_hour": 8, "work_end_hour": 17})
    assert r.status_code == 200
    body = r.json()
    assert body["work_start_hour"] == 8
    assert body["work_end_hour"] == 17


def test_blackout_dates_crud(client):
    assert client.get("/api/settings/blackout-dates").json() == []

    r = client.post(
        "/api/settings/blackout-dates", json={"date": "2026-07-04", "label": "Independence Day"}
    )
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["date"] == "2026-07-04"
    assert created["label"] == "Independence Day"

    listed = client.get("/api/settings/blackout-dates").json()
    assert [b["date"] for b in listed] == ["2026-07-04"]

    dup = client.post("/api/settings/blackout-dates", json={"date": "2026-07-04"})
    assert dup.status_code == 409

    assert client.delete(f"/api/settings/blackout-dates/{created['id']}").status_code == 204
    assert client.get("/api/settings/blackout-dates").json() == []


def test_delete_missing_blackout_date_is_404(client):
    assert client.delete("/api/settings/blackout-dates/999").status_code == 404
