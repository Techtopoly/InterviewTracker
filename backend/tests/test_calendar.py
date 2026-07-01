"""Calendar tests. The pure slot logic runs directly; the Google seams
(fetch_busy / create_event) and auth state are patched so nothing needs live
credentials.
"""

from datetime import date, datetime, timedelta

from routes.calendar import propose_slots
from tz_utils import PACIFIC


# --- Pure proposal logic ---
def test_propose_slots_skips_busy_and_spaces_across_days():
    now = datetime(2026, 7, 1, 9, 0, tzinfo=PACIFIC)  # Wednesday
    # July 2 (Thu) fully busy 9-17 (work hours 9-18 leaves only 17:00-18:00 free).
    # July 4/5 are Sat/Sun and must be skipped, so day=5 spans Thu, Fri, Sat,
    # Sun, Mon -> 3 usable weekdays (Thu, Fri, Mon).
    busy = [(datetime(2026, 7, 2, 9, 0, tzinfo=PACIFIC), datetime(2026, 7, 2, 17, 0, tzinfo=PACIFIC))]
    slots = propose_slots(busy, now=now, days=5, slot_minutes=30, count=3)

    assert len(slots) == 3
    assert len({s.date() for s, _ in slots}) == 3
    # Never same-day, never a weekend.
    assert all(s.date() > now.date() for s, _ in slots)
    assert all(s.date().weekday() < 5 for s, _ in slots)
    # July 2's earliest free slot is 17:00, not inside the busy block.
    july2 = next(s for s, _ in slots if s.date() == date(2026, 7, 2))
    assert july2.hour == 17
    for s, e in slots:
        assert not (s < busy[0][1] and e > busy[0][0])


def test_propose_slots_fills_within_a_day_when_needed():
    now = datetime(2026, 7, 1, 9, 0, tzinfo=PACIFIC)  # Wednesday
    slots = propose_slots([], now=now, days=1, slot_minutes=30, count=3)
    assert [s.strftime("%H:%M") for s, _ in slots] == ["09:00", "09:30", "10:00"]
    assert all(s.date() == date(2026, 7, 2) for s, _ in slots)  # tomorrow, not today


def test_propose_slots_excludes_weekends():
    now = datetime(2026, 7, 3, 9, 0, tzinfo=PACIFIC)  # Friday
    slots = propose_slots([], now=now, days=3, slot_minutes=30, count=10)
    assert len(slots) > 0
    assert all(s.date().weekday() < 5 for s, _ in slots)
    assert all(s.date() == date(2026, 7, 6) for s, _ in slots)  # only Monday is a weekday in range


def test_propose_slots_excludes_blackout_dates():
    now = datetime(2026, 7, 1, 9, 0, tzinfo=PACIFIC)  # Wednesday
    blackout = {date(2026, 7, 2)}
    slots = propose_slots([], now=now, days=2, slot_minutes=30, count=10, blackout_dates=blackout)
    assert len(slots) > 0
    assert all(s.date() == date(2026, 7, 3) for s, _ in slots)


def test_propose_slots_only_returns_half_hour_boundaries():
    now = datetime(2026, 7, 1, 9, 0, tzinfo=PACIFIC)
    # slot_minutes=20 would otherwise produce :20/:40 starts.
    slots = propose_slots([], now=now, days=1, slot_minutes=20, count=10, work_start=9, work_end=11)
    assert len(slots) > 0
    assert all(s.minute in (0, 30) for s, _ in slots)


def test_propose_slots_respects_buffer_around_other_slots():
    now = datetime(2026, 7, 1, 9, 0, tzinfo=PACIFIC)
    other = [(datetime(2026, 7, 2, 9, 0, tzinfo=PACIFIC), datetime(2026, 7, 2, 10, 0, tzinfo=PACIFIC))]
    slots = propose_slots(
        [], now=now, days=1, slot_minutes=30, count=10, other_slots=other, buffer_minutes=30
    )
    assert len(slots) > 0
    # other_slots ends at 10:00; a 30-minute buffer excludes anything before 10:30.
    assert all(s >= datetime(2026, 7, 2, 10, 30, tzinfo=PACIFIC) for s, _ in slots)


def test_propose_slots_returns_pacific_aware_datetimes():
    now = datetime(2026, 7, 1, 9, 0, tzinfo=PACIFIC)
    slots = propose_slots([], now=now, days=1, count=1)
    assert slots[0][0].tzinfo is not None
    assert slots[0][0].utcoffset() == now.utcoffset()


# --- Regression: the live "Missing time zone definition" 400 error ---
def test_create_event_sends_timezone(monkeypatch):
    import routes.calendar as cal

    captured = {}

    class _Exec:
        def execute(self):
            return {"id": "evt1"}

    class FakeEvents:
        def insert(self, calendarId, body):
            captured["body"] = body
            return _Exec()

    class FakeService:
        def events(self):
            return FakeEvents()

    monkeypatch.setattr(cal, "_service", lambda: FakeService())
    cal.create_event("2026-07-02T09:00:00-07:00", "2026-07-02T09:30:00-07:00", "Interview")

    assert captured["body"]["start"]["timeZone"] == "America/Los_Angeles"
    assert captured["body"]["end"]["timeZone"] == "America/Los_Angeles"


# --- Endpoint guards ---
def test_status_reports_unconfigured(client, monkeypatch):
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
    body = client.get("/api/calendar/status").json()
    assert body == {"configured": False, "authorized": False}


def test_propose_503_when_unconfigured(client, monkeypatch):
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
    resp = client.post("/api/calendar/propose", json={"application_id": 1})
    assert resp.status_code == 503


def test_propose_401_when_configured_but_unauthorized(client, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret")
    import routes.calendar as cal

    monkeypatch.setattr(cal, "is_authorized", lambda: False)
    resp = client.post("/api/calendar/propose", json={"application_id": 1})
    assert resp.status_code == 401


# --- Propose + confirm with Google mocked ---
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


def test_propose_writes_scheduling_proposal(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_busy", lambda days: [])

    app = _make_app(client)
    resp = client.post(
        "/api/calendar/propose",
        json={"application_id": app["id"], "slot_minutes": 30, "days": 7, "count": 2},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["proposal_id"] > 0
    assert len(body["slots"]) == 2
    for slot in body["slots"]:
        assert slot["id"] > 0
        assert slot["status"] == "pending"
        assert "start" in slot and "end" in slot


def test_confirm_creates_event_and_records_slot(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_busy", lambda days: [])
    monkeypatch.setattr(
        cal, "create_event", lambda start, end, summary: {"id": "evt123", "htmlLink": "http://x"}
    )

    app = _make_app(client)
    proposal = client.post(
        "/api/calendar/propose", json={"application_id": app["id"], "count": 1}
    ).json()
    slot = proposal["slots"][0]

    resp = client.post("/api/calendar/confirm", json={"slot_id": slot["id"]})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["event"]["id"] == "evt123"
    assert body["confirmed_slot"] == slot["start"]

    pending = client.get("/api/calendar/slots", params={"status": "pending"}).json()
    assert slot["id"] not in [s["id"] for s in pending]


def test_stale_refresh_token_scope_mismatch_is_clean_401(client, monkeypatch):
    """Regression: expanding SCOPES (e.g. adding documents.readonly for Docs
    sync) makes every refresh of a pre-existing token request scopes it was
    never consented for. Google rejects that with invalid_scope, which must
    surface as a 401 telling the user to re-authorize — not an unhandled 500
    on every calendar call."""
    from google.auth.exceptions import RefreshError
    import google.oauth2.credentials as creds_mod

    cal = _ready(monkeypatch)
    cal.token_path().write_text('{"token": "stale"}', encoding="utf-8")

    class FakeCreds:
        expired = True
        refresh_token = "rt"

        def refresh(self, request):
            raise RefreshError("invalid_scope: Bad Request")

    monkeypatch.setattr(
        creds_mod.Credentials,
        "from_authorized_user_file",
        classmethod(lambda cls, *a, **k: FakeCreds()),
    )

    app = _make_app(client)
    resp = client.post("/api/calendar/propose", json={"application_id": app["id"]})

    assert resp.status_code == 401
    assert "re-authorize" in resp.json()["detail"].lower()
    # The stale token is cleared so is_authorized() reflects reality afterward.
    assert not cal.token_path().exists()


def test_confirm_missing_slot_is_404(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "create_event", lambda *a, **k: {"id": "x"})
    resp = client.post("/api/calendar/confirm", json={"slot_id": 9999})
    assert resp.status_code == 404


def test_confirm_slot_already_confirmed_is_409(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_busy", lambda days: [])
    monkeypatch.setattr(cal, "create_event", lambda *a, **k: {"id": "evt"})

    app = _make_app(client)
    proposal = client.post(
        "/api/calendar/propose", json={"application_id": app["id"], "count": 1}
    ).json()
    slot_id = proposal["slots"][0]["id"]

    assert client.post("/api/calendar/confirm", json={"slot_id": slot_id}).status_code == 200
    resp = client.post("/api/calendar/confirm", json={"slot_id": slot_id})
    assert resp.status_code == 409


def test_discard_pending_slot(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_busy", lambda days: [])

    app = _make_app(client)
    proposal = client.post(
        "/api/calendar/propose", json={"application_id": app["id"], "count": 1}
    ).json()
    slot_id = proposal["slots"][0]["id"]

    resp = client.post(f"/api/calendar/slots/{slot_id}/discard")
    assert resp.status_code == 200
    assert resp.json()["status"] == "discarded"

    pending = client.get("/api/calendar/slots", params={"status": "pending"}).json()
    assert slot_id not in [s["id"] for s in pending]


def test_discard_non_pending_is_409(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_busy", lambda days: [])
    monkeypatch.setattr(cal, "create_event", lambda *a, **k: {"id": "evt"})

    app = _make_app(client)
    proposal = client.post(
        "/api/calendar/propose", json={"application_id": app["id"], "count": 1}
    ).json()
    slot_id = proposal["slots"][0]["id"]
    client.post("/api/calendar/confirm", json={"slot_id": slot_id})

    resp = client.post(f"/api/calendar/slots/{slot_id}/discard")
    assert resp.status_code == 409


def test_discard_missing_slot_is_404(client):
    resp = client.post("/api/calendar/slots/999/discard")
    assert resp.status_code == 404


def test_list_slots_filters_by_status(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_busy", lambda days: [])
    monkeypatch.setattr(cal, "create_event", lambda *a, **k: {"id": "evt"})

    app = _make_app(client)
    proposal = client.post(
        "/api/calendar/propose", json={"application_id": app["id"], "count": 2}
    ).json()
    slot_ids = [s["id"] for s in proposal["slots"]]
    client.post("/api/calendar/confirm", json={"slot_id": slot_ids[0]})

    pending = client.get("/api/calendar/slots", params={"status": "pending"}).json()
    confirmed = client.get("/api/calendar/slots", params={"status": "confirmed"}).json()
    assert [s["id"] for s in pending] == [slot_ids[1]]
    assert [s["id"] for s in confirmed] == [slot_ids[0]]
    assert confirmed[0]["company"] == "Acme"


def test_confirm_creates_new_round_when_none_specified(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_busy", lambda days: [])
    monkeypatch.setattr(cal, "create_event", lambda *a, **k: {"id": "evt"})

    app = _make_app(client)
    proposal = client.post(
        "/api/calendar/propose", json={"application_id": app["id"], "count": 1}
    ).json()
    slot = proposal["slots"][0]

    resp = client.post(
        "/api/calendar/confirm",
        json={"slot_id": slot["id"], "round_type": "Phone screen", "interviewer_names": "Jamie Fox"},
    )
    assert resp.status_code == 200, resp.text
    round_id = resp.json()["round_id"]

    detail = client.get(f"/api/applications/{app['id']}").json()
    assert len(detail["rounds"]) == 1
    created = detail["rounds"][0]
    assert created["id"] == round_id
    assert created["phase_number"] == 1
    assert created["round_type"] == "Phone screen"
    assert created["interviewer_names"] == "Jamie Fox"
    assert created["scheduled_at"] == slot["start"]


def test_confirm_attaches_to_existing_round(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_busy", lambda days: [])
    monkeypatch.setattr(cal, "create_event", lambda *a, **k: {"id": "evt"})

    app = _make_app(client)
    existing_round = client.post(
        f"/api/applications/{app['id']}/rounds", json={"phase_number": 1, "round_type": "Onsite"}
    ).json()
    proposal = client.post(
        "/api/calendar/propose", json={"application_id": app["id"], "count": 1}
    ).json()
    slot = proposal["slots"][0]

    resp = client.post(
        "/api/calendar/confirm", json={"slot_id": slot["id"], "round_id": existing_round["id"]}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["round_id"] == existing_round["id"]

    detail = client.get(f"/api/applications/{app['id']}").json()
    assert len(detail["rounds"]) == 1  # attached, not a second round
    assert detail["rounds"][0]["scheduled_at"] == slot["start"]
    assert detail["rounds"][0]["round_type"] == "Onsite"  # untouched field preserved


def test_confirm_round_id_from_other_application_is_404(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_busy", lambda days: [])
    monkeypatch.setattr(cal, "create_event", lambda *a, **k: {"id": "evt"})

    app_a = _make_app(client, company="A")
    app_b = _make_app(client, company="B")
    round_b = client.post(f"/api/applications/{app_b['id']}/rounds", json={"phase_number": 1}).json()
    proposal = client.post(
        "/api/calendar/propose", json={"application_id": app_a["id"], "count": 1}
    ).json()
    slot = proposal["slots"][0]

    resp = client.post(
        "/api/calendar/confirm", json={"slot_id": slot["id"], "round_id": round_b["id"]}
    )
    assert resp.status_code == 404


def test_confirm_last_contact_most_recent_wins(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_busy", lambda days: [])
    monkeypatch.setattr(cal, "create_event", lambda *a, **k: {"id": "evt"})

    # A far-future manual last_contact_date must not be clobbered by a
    # confirm whose slot date is earlier (near-term).
    app = _make_app(client, last_contact_date="2100-01-01", last_contact_name="Existing Contact")
    proposal = client.post(
        "/api/calendar/propose", json={"application_id": app["id"], "count": 1}
    ).json()
    slot_id = proposal["slots"][0]["id"]
    client.post("/api/calendar/confirm", json={"slot_id": slot_id})

    unchanged = client.get(f"/api/applications/{app['id']}").json()
    assert unchanged["last_contact_date"] == "2100-01-01"
    assert unchanged["last_contact_name"] == "Existing Contact"

    # A far-past manual last_contact_date IS updated by a newer confirm.
    app2 = _make_app(client, company="B", last_contact_date="2000-01-01")
    proposal2 = client.post(
        "/api/calendar/propose", json={"application_id": app2["id"], "count": 1}
    ).json()
    slot2 = proposal2["slots"][0]
    client.post(
        "/api/calendar/confirm", json={"slot_id": slot2["id"], "interviewer_names": "Jamie Fox"}
    )

    updated = client.get(f"/api/applications/{app2['id']}").json()
    expected_date = slot2["start"][:10]
    assert updated["last_contact_date"] == expected_date
    assert updated["last_contact_name"] == "Jamie Fox"


def test_propose_excludes_cross_application_pending_slots(client, monkeypatch):
    cal = _ready(monkeypatch)
    monkeypatch.setattr(cal, "fetch_busy", lambda days: [])

    app_a = _make_app(client, company="A")
    app_b = _make_app(client, company="B")

    resp_a = client.post(
        "/api/calendar/propose",
        json={"application_id": app_a["id"], "days": 9, "count": 1, "slot_minutes": 30},
    )
    slot_a = resp_a.json()["slots"][0]
    a_start = datetime.fromisoformat(slot_a["start"])
    a_end = datetime.fromisoformat(slot_a["end"])

    resp_b = client.post(
        "/api/calendar/propose",
        json={"application_id": app_b["id"], "days": 9, "count": 20, "slot_minutes": 30},
    )
    slots_b = resp_b.json()["slots"]
    assert len(slots_b) > 0

    buffer = timedelta(minutes=30)
    for s in slots_b:
        b_start = datetime.fromisoformat(s["start"])
        b_end = datetime.fromisoformat(s["end"])
        assert not (b_start < a_end + buffer and b_end > a_start - buffer)


# --- Regression: PKCE code_verifier must survive auth-url -> callback ---
def test_oauth_callback_reuses_saved_code_verifier(client, monkeypatch):
    """auth-url auto-generates a PKCE verifier on its Flow; the callback builds a
    fresh Flow. The verifier must be persisted and reused, else Google rejects
    the exchange with 'Missing code verifier'."""
    import itertools

    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret")
    import routes.calendar as cal

    counter = itertools.count()
    generated: list[str] = []

    class FakeFlow:
        fetched_with = None

        def __init__(self, code_verifier=None):
            # Mirror the real Flow: each fresh Flow auto-generates a UNIQUE
            # verifier, so a callback that ignores the saved one won't match.
            self.code_verifier = code_verifier or f"verifier-{next(counter)}"
            generated.append(self.code_verifier)

            class _Creds:
                def to_json(self_inner):
                    return '{"token": "x"}'

            self.credentials = _Creds()

        def authorization_url(self, **kwargs):
            return ("https://accounts.google.com/o/oauth2/auth?x=1", "state-123")

        def fetch_token(self, code=None):
            FakeFlow.fetched_with = self.code_verifier

    monkeypatch.setattr(cal, "_flow", lambda code_verifier=None: FakeFlow(code_verifier))

    # Start auth: generates verifier-0 and persists it.
    assert client.get("/api/calendar/auth-url").status_code == 200
    auth_verifier = generated[0]

    # Complete callback: must reuse the auth step's verifier, not a fresh one.
    resp = client.get("/oauth/callback", params={"code": "abc", "state": "state-123"})
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"status": "authorized"}
    assert FakeFlow.fetched_with == auth_verifier  # would be verifier-1 without the fix
    # State file is cleared after a successful exchange.
    assert not cal.oauth_state_path().exists()
