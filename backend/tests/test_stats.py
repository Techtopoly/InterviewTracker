from datetime import date, timedelta


def _make_app(client, **overrides):
    body = {"company": "Acme", "position_title": "Engineer"}
    body.update(overrides)
    resp = client.post("/api/applications", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_stats_default_window_is_last_7_days(client):
    resp = client.get("/api/stats/applications")
    assert resp.status_code == 200
    data = resp.json()
    assert data["days"] == 7
    assert len(data["daily_counts"]) == 7
    assert data["total_count"] == 0
    assert data["avg_per_day"] == 0.0
    assert data["ats_min"] is None
    assert data["ats_max"] is None
    assert data["ats_avg"] is None


def test_stats_counts_applications_within_range(client):
    today = date.today()
    yesterday = today - timedelta(days=1)
    outside = today - timedelta(days=30)

    _make_app(client, company="A", date_submitted=today.isoformat(), ats_score=80)
    _make_app(client, company="B", date_submitted=today.isoformat(), ats_score=90)
    _make_app(client, company="C", date_submitted=yesterday.isoformat(), ats_score=70)
    _make_app(client, company="D", date_submitted=outside.isoformat(), ats_score=100)  # outside window

    data = client.get("/api/stats/applications", params={"days": 7}).json()

    assert data["total_count"] == 3
    assert data["avg_per_day"] == round(3 / 7, 2)

    by_date = {d["date"]: d["count"] for d in data["daily_counts"]}
    assert by_date[today.isoformat()] == 2
    assert by_date[yesterday.isoformat()] == 1

    assert data["ats_count"] == 3
    assert data["ats_min"] == 70
    assert data["ats_max"] == 90
    assert data["ats_avg"] == 80.0


def test_stats_ignores_applications_without_date_submitted(client):
    _make_app(client, company="NoDate", ats_score=50)
    data = client.get("/api/stats/applications").json()
    assert data["total_count"] == 0
    assert data["ats_count"] == 0


def test_stats_days_param_adjusts_window(client):
    resp = client.get("/api/stats/applications", params={"days": 30})
    assert resp.status_code == 200
    data = resp.json()
    assert data["days"] == 30
    assert len(data["daily_counts"]) == 30
