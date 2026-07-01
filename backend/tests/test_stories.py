def _make_story(client, **overrides):
    body = {"title": "Led migration", "full_text": "S T A R..."}
    body.update(overrides)
    return client.post("/api/stories", json=body)


def test_create_and_list_stories(client):
    resp = _make_story(client, tags="leadership,scale")
    assert resp.status_code == 201, resp.text
    story = resp.json()
    assert story["title"] == "Led migration"
    assert story["tags"] == "leadership,scale"

    listed = client.get("/api/stories").json()
    assert len(listed) == 1


def test_patch_story(client):
    story = _make_story(client).json()
    resp = client.patch(f"/api/stories/{story['id']}", json={"tags": "conflict"})
    assert resp.status_code == 200
    assert resp.json()["tags"] == "conflict"


def test_delete_story(client):
    story = _make_story(client).json()
    assert client.delete(f"/api/stories/{story['id']}").status_code == 204
    assert client.patch(f"/api/stories/{story['id']}", json={"tags": "x"}).status_code == 404


def test_missing_story_is_404(client):
    assert client.patch("/api/stories/999", json={"tags": "x"}).status_code == 404
    assert client.delete("/api/stories/999").status_code == 404
