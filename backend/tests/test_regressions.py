"""Regression tests for two production-only bugs.

1. SQLite connections raised "created in a thread ... used in another thread"
   under uvicorn because FastAPI moves sync handlers/teardown across threadpool
   threads. connect() must set check_same_thread=False.
2. .env was never loaded, so ANTHROPIC_API_KEY looked unset and AI routes
   returned 503. config.load_environment() must read a .env file into os.environ.
"""

import os
import threading

from config import load_environment
from db import connect


def test_connection_is_usable_across_threads(client):
    # client fixture points TRACKER_DB_PATH at a temp DB and initializes it.
    conn = connect()
    result: dict = {}

    def use_it():
        try:
            conn.execute("SELECT 1").fetchone()
            result["ok"] = True
        except Exception as e:  # pragma: no cover - only on regression
            result["error"] = str(e)

    t = threading.Thread(target=use_it)
    t.start()
    t.join()
    conn.close()
    assert result.get("ok") is True, result.get("error")


def test_load_environment_reads_env_file(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("REGRESSION_TEST_KEY=from-dotenv\n", encoding="utf-8")
    monkeypatch.delenv("REGRESSION_TEST_KEY", raising=False)

    load_environment(env_file)
    assert os.environ["REGRESSION_TEST_KEY"] == "from-dotenv"


def test_load_environment_does_not_override_existing(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("REGRESSION_TEST_KEY=from-dotenv\n", encoding="utf-8")
    monkeypatch.setenv("REGRESSION_TEST_KEY", "already-set")

    load_environment(env_file)  # override=False by default
    assert os.environ["REGRESSION_TEST_KEY"] == "already-set"
