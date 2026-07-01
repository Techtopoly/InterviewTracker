"""Google Docs resume/cover-letter sync: doc-id extraction (pure) and the
sync endpoints with the Docs API call mocked out (fetch_doc_text seam).
"""

import httplib2
import pytest
from googleapiclient.errors import HttpError

from routes.calendar import extract_doc_id


def _http_error(status: int) -> HttpError:
    return HttpError(httplib2.Response({"status": str(status)}), b"error content")


# --- extract_doc_id (pure) ---
def test_extract_doc_id_from_share_url():
    url = "https://docs.google.com/document/d/1AbCdEfGhIjKlMnOp/edit?usp=sharing"
    assert extract_doc_id(url) == "1AbCdEfGhIjKlMnOp"


def test_extract_doc_id_from_bare_id():
    assert extract_doc_id("1AbCdEfGhIjKlMnOp") == "1AbCdEfGhIjKlMnOp"


def test_extract_doc_id_from_url_with_trailing_fragment():
    url = "https://docs.google.com/document/d/1AbCdEfGhIjKlMnOp/edit#heading=h.abc123"
    assert extract_doc_id(url) == "1AbCdEfGhIjKlMnOp"


def test_extract_doc_id_rejects_unparseable_string():
    with pytest.raises(ValueError):
        extract_doc_id("not a doc link or id!!")


# --- Sync endpoints (fetch_doc_text mocked) ---
def _ready(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret")
    import routes.calendar as cal

    monkeypatch.setattr(cal, "is_authorized", lambda: True)
    return cal


def _make_app(client, **overrides):
    body = {"company": "Acme", "position_title": "Eng"}
    body.update(overrides)
    return client.post("/api/applications", json=body).json()


def test_sync_resume_doc_updates_application(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_doc_text", lambda doc_id: "My resume text")

    app = _make_app(client)
    resp = client.post(
        f"/api/applications/{app['id']}/sync-resume-doc",
        json={"doc_url_or_id": "https://docs.google.com/document/d/abc123/edit"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["doc_id"] == "abc123"
    assert body["resume_text"] == "My resume text"

    updated = client.get(f"/api/applications/{app['id']}").json()
    assert updated["resume_text"] == "My resume text"
    assert updated["resume_doc_id"] == "abc123"


def test_sync_cover_letter_doc_updates_application(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_doc_text", lambda doc_id: "My cover letter")

    app = _make_app(client)
    resp = client.post(
        f"/api/applications/{app['id']}/sync-cover-letter-doc",
        json={"doc_url_or_id": "xyz789"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["doc_id"] == "xyz789"
    assert body["cover_letter_text"] == "My cover letter"

    updated = client.get(f"/api/applications/{app['id']}").json()
    assert updated["cover_letter_text"] == "My cover letter"
    assert updated["cover_letter_doc_id"] == "xyz789"


def test_sync_resume_doc_missing_application_is_404(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_doc_text", lambda doc_id: "text")
    resp = client.post(
        "/api/applications/9999/sync-resume-doc", json={"doc_url_or_id": "abc123"}
    )
    assert resp.status_code == 404


def test_sync_resume_doc_401_when_not_authorized(client, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret")
    import routes.calendar as cal

    monkeypatch.setattr(cal, "is_authorized", lambda: False)

    app = _make_app(client)
    resp = client.post(
        f"/api/applications/{app['id']}/sync-resume-doc", json={"doc_url_or_id": "abc123"}
    )
    assert resp.status_code == 401


def test_sync_resume_doc_invalid_link_is_400(client, monkeypatch):
    _ready(monkeypatch)
    app = _make_app(client)
    resp = client.post(
        f"/api/applications/{app['id']}/sync-resume-doc",
        json={"doc_url_or_id": "not a doc link or id!!"},
    )
    assert resp.status_code == 400


def test_sync_resume_doc_insufficient_scope_is_403(client, monkeypatch):
    cal = _ready(monkeypatch)

    def raise_403(doc_id):
        raise _http_error(403)

    monkeypatch.setattr(cal, "fetch_doc_text", raise_403)

    app = _make_app(client)
    resp = client.post(
        f"/api/applications/{app['id']}/sync-resume-doc", json={"doc_url_or_id": "abc123"}
    )
    assert resp.status_code == 403
    assert "re-authorize" in resp.json()["detail"].lower()


def test_sync_resume_doc_other_google_error_is_502(client, monkeypatch):
    cal = _ready(monkeypatch)

    def raise_500(doc_id):
        raise _http_error(500)

    monkeypatch.setattr(cal, "fetch_doc_text", raise_500)

    app = _make_app(client)
    resp = client.post(
        f"/api/applications/{app['id']}/sync-resume-doc", json={"doc_url_or_id": "abc123"}
    )
    assert resp.status_code == 502
