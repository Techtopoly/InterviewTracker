"""FastAPI app: registers /api routes, initializes SQLite on startup, and
serves the built React SPA as static files when frontend/dist exists.

Run from backend/:  uvicorn main:app --reload
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from config import load_environment

# Load .env before anything reads os.environ (API keys, OAuth creds).
load_environment()

from db import init_db  # noqa: E402
from routes import ai, applications, bulk, calendar, queue, rounds, settings, stats, stories  # noqa: E402
from scheduler import start_scheduler, stop_scheduler  # noqa: E402

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


app = FastAPI(title="Job Application Tracker", lifespan=lifespan)

# Dev: Vite runs on a separate origin. Production serves the SPA same-origin.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(applications.router)
app.include_router(rounds.router)
app.include_router(stories.router)
app.include_router(ai.router)
app.include_router(calendar.router)
app.include_router(settings.router)
app.include_router(queue.router)
app.include_router(bulk.router)
app.include_router(stats.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


# Mount the built SPA last so /api/* takes precedence. Only if a build exists.
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="spa")
