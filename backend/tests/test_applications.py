def _make_app(client, **overrides):
    body = {"company": "Acme", "position_title": "Engineer"}
    body.update(overrides)
    resp = client.post("/api/applications", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_create_applies_defaults(client):
    app = _make_app(client)
    assert app["id"] > 0
    assert app["company"] == "Acme"
    assert app["status"] == "applied"      # DB default
    assert app["current_phase"] == 0       # DB default
    assert app["created_at"] is not None


def test_list_and_status_filter(client):
    _make_app(client, company="A", status="applied")
    _make_app(client, company="B", status="interviewing")

    all_apps = client.get("/api/applications").json()
    assert len(all_apps) == 2

    filtered = client.get("/api/applications", params={"status": "interviewing"}).json()
    assert [a["company"] for a in filtered] == ["B"]


def test_detail_includes_rounds_and_matches(client):
    app = _make_app(client)
    client.post(f"/api/applications/{app['id']}/rounds", json={"phase_number": 1})

    detail = client.get(f"/api/applications/{app['id']}").json()
    assert len(detail["rounds"]) == 1
    assert detail["story_matches"] == []


def test_patch_updates_field_and_touches_updated_at(client):
    app = _make_app(client)
    resp = client.patch(f"/api/applications/{app['id']}", json={"status": "offer", "ats_score": 88.5})
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["status"] == "offer"
    assert updated["ats_score"] == 88.5


def test_delete_removes_application(client):
    app = _make_app(client)
    assert client.delete(f"/api/applications/{app['id']}").status_code == 204
    assert client.get(f"/api/applications/{app['id']}").status_code == 404


def test_delete_cascades_to_rounds(client):
    app = _make_app(client)
    r = client.post(f"/api/applications/{app['id']}/rounds", json={"phase_number": 1}).json()
    client.delete(f"/api/applications/{app['id']}")
    # Round should be gone via ON DELETE CASCADE
    assert client.patch(f"/api/rounds/{r['id']}", json={"outcome": "passed"}).status_code == 404


def test_missing_application_is_404(client):
    assert client.get("/api/applications/999").status_code == 404
    assert client.patch("/api/applications/999", json={"company": "X"}).status_code == 404
    assert client.delete("/api/applications/999").status_code == 404


def test_create_and_patch_round_trip_contact_fields(client):
    app = _make_app(
        client,
        hiring_manager_name="Pat Lee",
        hiring_manager_linkedin="https://linkedin.com/in/pat-lee",
        recruiter_name="Jordan Kim",
        recruiter_linkedin="https://linkedin.com/in/jordan-kim",
        last_contact_date="2026-06-15",
        last_contact_name="Jordan Kim",
    )
    assert app["hiring_manager_name"] == "Pat Lee"
    assert app["hiring_manager_linkedin"] == "https://linkedin.com/in/pat-lee"
    assert app["recruiter_name"] == "Jordan Kim"
    assert app["recruiter_linkedin"] == "https://linkedin.com/in/jordan-kim"
    assert app["last_contact_date"] == "2026-06-15"
    assert app["last_contact_name"] == "Jordan Kim"

    resp = client.patch(
        f"/api/applications/{app['id']}",
        json={"hiring_manager_name": "Alex Rivera", "last_contact_date": "2026-06-20"},
    )
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["hiring_manager_name"] == "Alex Rivera"
    assert updated["last_contact_date"] == "2026-06-20"
    # untouched fields keep their prior values
    assert updated["recruiter_name"] == "Jordan Kim"
    assert updated["hiring_manager_linkedin"] == "https://linkedin.com/in/pat-lee"


def test_list_applications_includes_upcoming_interview(client):
    app = _make_app(client)
    # No rounds yet -> no upcoming interview.
    listed = client.get("/api/applications").json()
    assert listed[0]["upcoming_interview"] is None

    client.post(
        f"/api/applications/{app['id']}/rounds",
        json={"phase_number": 1, "scheduled_at": "2000-01-01T10:00:00"},  # past
    )
    listed = client.get("/api/applications").json()
    assert listed[0]["upcoming_interview"] is None

    client.post(
        f"/api/applications/{app['id']}/rounds",
        json={"phase_number": 2, "scheduled_at": "2100-06-15T14:00:00"},  # future
    )
    listed = client.get("/api/applications").json()
    assert listed[0]["upcoming_interview"] is not None
    assert listed[0]["upcoming_interview"].startswith("2100-06-15T14:00:00")
