"""In-process scheduler for the nightly bulk run.

A single interval job wakes periodically, starts a bulk run when one is due
(``settings.next_run_at`` has passed), and finalizes any batches that have since
ended. APScheduler is imported lazily and all failures are swallowed so a
missing dependency or a bad tick never takes down the API.

Disabled entirely when ``DISABLE_SCHEDULER=1`` (used by the test suite).
"""

import os
from datetime import datetime

import bulk
from db import connect
from routes.settings import ensure_settings

_scheduler = None
TICK_MINUTES = 30


def _due(settings: dict, now: datetime) -> bool:
    nra = settings.get("next_run_at")
    if not nra:
        return False
    try:
        return datetime.fromisoformat(nra) <= now
    except ValueError:
        return False


def scheduler_tick() -> None:
    conn = connect()
    try:
        now = datetime.now()
        settings = ensure_settings(conn)
        if _due(settings, now):
            bulk.start_bulk_run(conn, now=now)
        bulk.poll_running_runs(conn, now=now)
    finally:
        conn.close()


def start_scheduler():
    global _scheduler
    if os.environ.get("DISABLE_SCHEDULER") == "1":
        return None
    try:
        from apscheduler.schedulers.background import BackgroundScheduler

        _scheduler = BackgroundScheduler(daemon=True)
        _scheduler.add_job(scheduler_tick, "interval", minutes=TICK_MINUTES, id="bulk-tick")
        _scheduler.start()
    except Exception:
        _scheduler = None
    return _scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        try:
            _scheduler.shutdown(wait=False)
        except Exception:
            pass
        _scheduler = None
