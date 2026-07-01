"""Environment loading.

Reads `backend/.env` (ANTHROPIC_API_KEY, Google OAuth creds, etc.) into the
process environment. Without this, `os.environ.get("ANTHROPIC_API_KEY")` is
empty and the AI/calendar routes report "not configured". `.env` is gitignored
and never committed.
"""

from pathlib import Path

from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent / ".env"


def load_environment(path: Path = ENV_PATH, *, override: bool = False) -> None:
    """Load a .env file. `override=False` keeps already-set env vars (e.g. test
    values injected via monkeypatch) authoritative."""
    load_dotenv(path, override=override)
