"""Google Calendar integration (Phase 5 — the most fragile piece, built last).

Every route is guarded so the rest of the app runs cleanly when OAuth isn't
configured: 503 when GOOGLE_CLIENT_ID/SECRET are missing, 401 when there's no
saved token yet. Google client calls live behind `fetch_busy` / `create_event`
seams so tests can exercise the logic without live credentials, and the slot
proposal logic is a pure, independently-testable function.

OAuth: installed-app / web flow, redirect http://localhost:8000/oauth/callback,
refresh token persisted to data/token.json (gitignored).
"""

import json
import os
import re
import sqlite3
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from db import get_conn, get_db_path
from models import ConfirmIn, ProposeIn, SyncDocIn
from routes._helpers import rows_to_list
from routes.settings import ensure_settings
from tz_utils import PACIFIC, parse_as_pacific

router = APIRouter(tags=["calendar"])

# documents.readonly (not drive.readonly, which would grant read access to the
# user's entire Drive; not drive.file, which only covers files created
# through this app's own upload/picker flow) — scoped specifically to reading
# the content of a Google Doc the user already owns and pastes a link to.
SCOPES = [
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/documents.readonly",
]
REDIRECT_URI = os.environ.get("GOOGLE_REDIRECT_URI", "http://localhost:8000/oauth/callback")


# --- Configuration / auth state ---
def is_configured() -> bool:
    return bool(os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"))


def token_path():
    return get_db_path().parent / "token.json"


def oauth_state_path():
    return get_db_path().parent / "oauth_state.json"


def is_authorized() -> bool:
    return token_path().exists()


def _save_oauth_state(state: str, code_verifier: str) -> None:
    """Persist the PKCE code_verifier (+ state) between the auth-url request and
    the callback. Without it, the callback's Flow has no verifier and Google
    rejects the exchange with 'Missing code verifier'."""
    oauth_state_path().write_text(
        json.dumps({"state": state, "code_verifier": code_verifier}), encoding="utf-8"
    )


def _load_oauth_state() -> dict:
    p = oauth_state_path()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def _clear_oauth_state() -> None:
    oauth_state_path().unlink(missing_ok=True)


def require_configured():
    if not is_configured():
        raise HTTPException(
            status_code=503,
            detail="Calendar not configured (set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)",
        )


def require_ready():
    require_configured()
    if not is_authorized():
        raise HTTPException(status_code=401, detail="Calendar not authorized — GET /api/calendar/auth-url")


# --- Pure proposal logic (no Google dependency) ---
def _overlaps(s: datetime, e: datetime, busy) -> bool:
    return any(s < b_end and e > b_start for b_start, b_end in busy)


def _space(slots, count):
    """Pick up to `count` slots, favoring spread across distinct days first."""
    by_day: dict = {}
    for s, e in slots:
        by_day.setdefault(s.date(), []).append((s, e))

    picked = []
    for day in sorted(by_day):  # one earliest slot per day
        picked.append(by_day[day][0])
        if len(picked) >= count:
            return picked[:count]
    for day in sorted(by_day):  # then fill from remaining slots
        for slot in by_day[day][1:]:
            if len(picked) >= count:
                return picked[:count]
            picked.append(slot)
    return picked[:count]


def _pad(slots, buffer_minutes: int):
    """Widen each (start, end) by buffer_minutes on both sides."""
    d = timedelta(minutes=buffer_minutes)
    return [(s - d, e + d) for s, e in slots]


def propose_slots(
    busy,
    *,
    now: datetime,
    days: int = 7,
    slot_minutes: int = 30,
    count: int = 3,
    work_start: int = 9,
    work_end: int = 18,
    blackout_dates: Optional[set] = None,
    other_slots=None,
    buffer_minutes: int = 30,
):
    """Return up to `count` non-overlapping candidate slots within working hours,
    spaced across different days. `busy` is a list of (start, end) datetimes.

    Candidates always start tomorrow (never same-day as `now`), skip weekends
    and `blackout_dates`, and land only on the hour or half-hour. `other_slots`
    (our own pending/confirmed proposals, typically across all applications)
    gets a `buffer_minutes` pad on each side so nothing is offered back-to-back
    with an already-held interview; real calendar `busy` blocks are excluded
    exactly, without padding.
    """
    slot = timedelta(minutes=slot_minutes)
    blackout_dates = blackout_dates or set()
    excluded = list(busy) + _pad(other_slots or [], buffer_minutes)
    candidates = []
    for d in range(1, days + 1):
        day = (now + timedelta(days=d)).date()
        if day.weekday() >= 5:  # Saturday, Sunday
            continue
        if day in blackout_dates:
            continue
        tzinfo = now.tzinfo
        cur = datetime.combine(day, time(work_start, tzinfo=tzinfo))
        end_of_day = datetime.combine(day, time(work_end, tzinfo=tzinfo))
        while cur + slot <= end_of_day:
            s, e = cur, cur + slot
            if s.minute in (0, 30) and not _overlaps(s, e, excluded):
                candidates.append((s, e))
            cur = cur + slot
    return _space(candidates, count)


# --- Google seams (patched in tests; live code only runs when authorized) ---
def _credentials():
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = Credentials.from_authorized_user_file(str(token_path()), SCOPES)
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError:
            # Most commonly: SCOPES grew (e.g. Docs sync added documents.readonly)
            # since this refresh token was issued, and Google rejects a refresh
            # request for scopes the user never consented to with
            # invalid_scope. The saved token is no longer usable — clear it so
            # is_authorized() reflects reality and the user gets a clean
            # re-authorize prompt instead of a 500 on every request.
            _clear_oauth_state()
            token_path().unlink(missing_ok=True)
            raise HTTPException(
                status_code=401,
                detail="Calendar authorization expired or its scope changed — "
                "re-authorize at GET /api/calendar/auth-url",
            )
        token_path().write_text(creds.to_json(), encoding="utf-8")
    return creds


def _service():
    from googleapiclient.discovery import build

    return build("calendar", "v3", credentials=_credentials(), cache_discovery=False)


_DOC_ID_RE = re.compile(r"/document/d/([a-zA-Z0-9_-]+)")


def extract_doc_id(text: str) -> str:
    """Pull a Google Doc id out of a pasted share URL, or accept a bare id."""
    text = text.strip()
    m = _DOC_ID_RE.search(text)
    if m:
        return m.group(1)
    if re.fullmatch(r"[a-zA-Z0-9_-]+", text):
        return text
    raise ValueError("Could not find a Google Doc ID in the provided URL")


def _docs_service():
    from googleapiclient.discovery import build

    return build("docs", "v1", credentials=_credentials(), cache_discovery=False)


def fetch_doc_text(doc_id: str) -> str:
    service = _docs_service()
    doc = service.documents().get(documentId=doc_id).execute()
    parts = []
    for el in doc.get("body", {}).get("content", []):
        for pe in el.get("paragraph", {}).get("elements", []):
            run = pe.get("textRun")
            if run:
                parts.append(run.get("content", ""))
    return "".join(parts).strip()


def _flow(code_verifier: str | None = None):
    from google_auth_oauthlib.flow import Flow

    client_config = {
        "web": {
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [REDIRECT_URI],
        }
    }
    return Flow.from_client_config(
        client_config, scopes=SCOPES, redirect_uri=REDIRECT_URI, code_verifier=code_verifier
    )


def fetch_busy(days: int):
    """Query free/busy for the primary calendar; returns [(start, end), ...]
    as Pacific-aware datetimes."""
    service = _service()
    now = datetime.now(timezone.utc)
    body = {
        "timeMin": now.isoformat(),
        "timeMax": (now + timedelta(days=days)).isoformat(),
        "items": [{"id": "primary"}],
    }
    resp = service.freebusy().query(body=body).execute()
    return [
        (parse_as_pacific(b["start"]), parse_as_pacific(b["end"]))
        for b in resp["calendars"]["primary"]["busy"]
    ]


def create_event(start: str, end: str, summary: str):
    service = _service()
    event = {
        "summary": summary,
        "start": {"dateTime": start, "timeZone": "America/Los_Angeles"},
        "end": {"dateTime": end, "timeZone": "America/Los_Angeles"},
    }
    return service.events().insert(calendarId="primary", body=event).execute()


def _get_app(conn: sqlite3.Connection, app_id: int):
    row = conn.execute("SELECT id FROM applications WHERE id = ?", (app_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Application not found")


# --- Routes ---
@router.get("/api/calendar/status")
def calendar_status():
    return {"configured": is_configured(), "authorized": is_authorized()}


@router.get("/api/calendar/auth-url")
def auth_url():
    require_configured()
    flow = _flow()
    url, state = flow.authorization_url(access_type="offline", prompt="consent")
    # authorization_url() auto-generated the PKCE verifier on `flow`; persist it
    # so the callback (a fresh Flow) can complete the token exchange.
    _save_oauth_state(state, flow.code_verifier)
    return {"auth_url": url}


@router.get("/oauth/callback")
def oauth_callback(code: str, state: str | None = None):
    require_configured()
    saved = _load_oauth_state()
    flow = _flow(code_verifier=saved.get("code_verifier"))
    flow.fetch_token(code=code)
    token_path().write_text(flow.credentials.to_json(), encoding="utf-8")
    _clear_oauth_state()
    return {"status": "authorized"}


@router.get("/api/calendar/availability")
def availability(days: int = 7):
    require_ready()
    busy = fetch_busy(days)
    open_slots = propose_slots(busy, now=datetime.now(PACIFIC), days=days, count=10 ** 6)
    return {
        "busy": [[s.isoformat(), e.isoformat()] for s, e in busy],
        "open": [{"start": s.isoformat(), "end": e.isoformat()} for s, e in open_slots],
    }


@router.post("/api/calendar/propose")
def propose(payload: ProposeIn, conn: sqlite3.Connection = Depends(get_conn)):
    require_ready()
    _get_app(conn, payload.application_id)
    settings = ensure_settings(conn)
    blackout_dates = {
        date.fromisoformat(r["date"]) for r in conn.execute("SELECT date FROM blackout_dates").fetchall()
    }
    other_rows = conn.execute(
        "SELECT start_at, end_at FROM proposed_slots WHERE status IN ('pending', 'confirmed')"
    ).fetchall()
    other_slots = [(parse_as_pacific(r["start_at"]), parse_as_pacific(r["end_at"])) for r in other_rows]

    busy = fetch_busy(payload.days)
    slots = propose_slots(
        busy,
        now=datetime.now(PACIFIC),
        days=payload.days,
        slot_minutes=payload.slot_minutes,
        count=payload.count,
        work_start=settings["work_start_hour"],
        work_end=settings["work_end_hour"],
        blackout_dates=blackout_dates,
        other_slots=other_slots,
    )

    cur = conn.execute(
        "INSERT INTO scheduling_proposals (application_id) VALUES (?)", (payload.application_id,)
    )
    proposal_id = cur.lastrowid
    slot_rows = []
    for s, e in slots:
        slot_cur = conn.execute(
            "INSERT INTO proposed_slots (proposal_id, application_id, start_at, end_at) VALUES (?, ?, ?, ?)",
            (proposal_id, payload.application_id, s.isoformat(), e.isoformat()),
        )
        slot_rows.append({"id": slot_cur.lastrowid, "start": s.isoformat(), "end": e.isoformat(), "status": "pending"})
    conn.commit()
    return {"proposal_id": proposal_id, "slots": slot_rows}


@router.get("/api/calendar/slots")
def list_slots(status: Optional[str] = None, conn: sqlite3.Connection = Depends(get_conn)):
    sql = (
        "SELECT ps.*, a.company, a.position_title FROM proposed_slots ps "
        "JOIN applications a ON a.id = ps.application_id"
    )
    params: list = []
    if status:
        sql += " WHERE ps.status = ?"
        params.append(status)
    sql += " ORDER BY ps.start_at"
    return rows_to_list(conn.execute(sql, params).fetchall())


@router.post("/api/calendar/slots/{slot_id}/discard")
def discard_slot(slot_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    row = conn.execute("SELECT * FROM proposed_slots WHERE id = ?", (slot_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Slot not found")
    if row["status"] != "pending":
        raise HTTPException(status_code=409, detail=f"Slot already {row['status']}")
    conn.execute("UPDATE proposed_slots SET status = 'discarded' WHERE id = ?", (slot_id,))
    conn.commit()
    return {"id": slot_id, "status": "discarded"}


def _maybe_update_last_contact(
    conn: sqlite3.Connection, app_id: int, contact_date: str, contact_name: Optional[str]
) -> None:
    """"Most recent wins": a scheduling confirm almost always represents fresh
    contact, but shouldn't clobber a more-recently-entered manual contact
    (e.g. re-confirming/editing an older round after a newer manual entry)."""
    row = conn.execute(
        "SELECT last_contact_date FROM applications WHERE id = ?", (app_id,)
    ).fetchone()
    current = row["last_contact_date"] if row else None
    if current is None or contact_date >= current:
        conn.execute(
            "UPDATE applications SET last_contact_date = ?, "
            "last_contact_name = COALESCE(?, last_contact_name), updated_at = CURRENT_TIMESTAMP "
            "WHERE id = ?",
            (contact_date, contact_name, app_id),
        )


@router.post("/api/calendar/confirm")
def confirm(payload: ConfirmIn, conn: sqlite3.Connection = Depends(get_conn)):
    require_ready()
    slot = conn.execute("SELECT * FROM proposed_slots WHERE id = ?", (payload.slot_id,)).fetchone()
    if slot is None:
        raise HTTPException(status_code=404, detail="Slot not found")
    if slot["status"] != "pending":
        raise HTTPException(status_code=409, detail=f"Slot already {slot['status']}")

    app_id = slot["application_id"]

    if payload.round_id is not None:
        round_row = conn.execute(
            "SELECT id FROM interview_rounds WHERE id = ? AND application_id = ?",
            (payload.round_id, app_id),
        ).fetchone()
        if round_row is None:
            raise HTTPException(status_code=404, detail="Round not found for this application")
        round_id = payload.round_id
        conn.execute(
            "UPDATE interview_rounds SET scheduled_at = ?, "
            "interviewer_names = COALESCE(?, interviewer_names) WHERE id = ?",
            (slot["start_at"], payload.interviewer_names, round_id),
        )
    else:
        next_phase = conn.execute(
            "SELECT COALESCE(MAX(phase_number), 0) + 1 AS n FROM interview_rounds WHERE application_id = ?",
            (app_id,),
        ).fetchone()["n"]
        round_cur = conn.execute(
            "INSERT INTO interview_rounds "
            "(application_id, phase_number, round_type, scheduled_at, interviewer_names) "
            "VALUES (?, ?, ?, ?, ?)",
            (app_id, next_phase, payload.round_type, slot["start_at"], payload.interviewer_names),
        )
        round_id = round_cur.lastrowid

    event = create_event(slot["start_at"], slot["end_at"], payload.summary or "Interview")
    conn.execute(
        "UPDATE proposed_slots SET status = 'confirmed', round_id = ? WHERE id = ?",
        (round_id, payload.slot_id),
    )

    contact_date = parse_as_pacific(slot["start_at"]).date().isoformat()
    _maybe_update_last_contact(conn, app_id, contact_date, payload.interviewer_names)

    conn.commit()
    return {
        "event": event,
        "slot_id": payload.slot_id,
        "round_id": round_id,
        "confirmed_slot": slot["start_at"],
    }


def _fetch_doc_or_error(doc_url_or_id: str) -> tuple[str, str]:
    """Resolve a pasted Doc URL/id to (doc_id, plain_text), or raise the right HTTPException."""
    from googleapiclient.errors import HttpError

    try:
        doc_id = extract_doc_id(doc_url_or_id)
        text = fetch_doc_text(doc_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HttpError as e:
        if e.resp.status == 403:
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions — re-authorize Calendar to grant Google Docs access",
            )
        raise HTTPException(status_code=502, detail="Google Docs request failed")
    return doc_id, text


@router.post("/api/applications/{app_id}/sync-resume-doc")
def sync_resume_doc(app_id: int, payload: SyncDocIn, conn: sqlite3.Connection = Depends(get_conn)):
    _get_app(conn, app_id)
    require_ready()
    doc_id, text = _fetch_doc_or_error(payload.doc_url_or_id)
    conn.execute(
        "UPDATE applications SET resume_text = ?, resume_doc_id = ?, updated_at = CURRENT_TIMESTAMP "
        "WHERE id = ?",
        (text, doc_id, app_id),
    )
    conn.commit()
    return {"doc_id": doc_id, "resume_text": text}


@router.post("/api/applications/{app_id}/sync-cover-letter-doc")
def sync_cover_letter_doc(app_id: int, payload: SyncDocIn, conn: sqlite3.Connection = Depends(get_conn)):
    _get_app(conn, app_id)
    require_ready()
    doc_id, text = _fetch_doc_or_error(payload.doc_url_or_id)
    conn.execute(
        "UPDATE applications SET cover_letter_text = ?, cover_letter_doc_id = ?, "
        "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (text, doc_id, app_id),
    )
    conn.commit()
    return {"doc_id": doc_id, "cover_letter_text": text}
