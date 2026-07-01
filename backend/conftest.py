"""Pytest config: put backend/ on sys.path and provide an isolated-DB client.

Each test gets a fresh temp SQLite file via TRACKER_DB_PATH; the DB path is
resolved per-connection, so pointing the env var at a temp file fully isolates
tests from each other and from the real data/tracker.db.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACKER_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("DISABLE_SCHEDULER", "1")  # no background threads in tests
    import main

    with TestClient(main.app) as c:
        yield c
