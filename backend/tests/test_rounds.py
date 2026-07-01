def _app_id(client):
    resp = client.post("/api/applications", json={"company": "Acme", "position_title": "Eng"})
    return resp.json()["id"]


def test_add_round_to_application(client):
    app_id = _app_id(client)
    resp = client.post(
        f"/api/applications/{app_id}/rounds",
        json={"phase_number": 1, "round_type": "phone screen"},
    )
    assert resp.status_code == 201, resp.text
    r = resp.json()
    assert r["application_id"] == app_id
    assert r["phase_number"] == 1
    assert r["round_type"] == "phone screen"


def test_add_round_to_missing_application_is_404(client):
    assert client.post("/api/applications/999/rounds", json={"phase_number": 1}).status_code == 404


def test_patch_round(client):
    app_id = _app_id(client)
    r = client.post(f"/api/applications/{app_id}/rounds", json={"phase_number": 1}).json()
    resp = client.patch(f"/api/rounds/{r['id']}", json={"outcome": "passed", "post_notes": "went well"})
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["outcome"] == "passed"
    assert updated["post_notes"] == "went well"


def test_delete_round(client):
    app_id = _app_id(client)
    r = client.post(f"/api/applications/{app_id}/rounds", json={"phase_number": 1}).json()
    assert client.delete(f"/api/rounds/{r['id']}").status_code == 204
    assert client.patch(f"/api/rounds/{r['id']}", json={"outcome": "passed"}).status_code == 404
