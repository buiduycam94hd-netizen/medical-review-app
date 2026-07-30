"""FastAPI backend and static PWA host for Medical Review App v0.9."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from api.app_context import CLEANUP_SERVICE, DATABASE
from api.routes.projects import router as projects_router
from api.routes.session import router as session_router
from api.routes.studio import router as studio_router
from core.ai_settings import AISettings


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PWA_DIR = PROJECT_ROOT / "web_pwa"


@asynccontextmanager
async def lifespan(app: FastAPI):
    del app
    DATABASE.initialize()
    DATABASE.mark_active_jobs_interrupted()
    CLEANUP_SERVICE.cleanup_expired()
    yield


app = FastAPI(
    title="Medical Review App API",
    version="0.9.0",
    description=(
        "Local-first Human Review Studio with persistent projects, "
        "multi-source provenance, figure cropping, review versions, "
        "quality checks, and verified DOCX rendering."
    ),
    lifespan=lifespan,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data: blob:; "
        "style-src 'self'; script-src 'self'; connect-src 'self'"
    )

    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"

    return response


@app.get("/api/health")
def health() -> dict[str, object]:
    settings = AISettings.from_environment()
    return {
        "status": "ok",
        "version": "0.9.0",
        "default_model": settings.model,
        "mock_default": settings.mock_ai,
        "max_sources": 5,
        "max_source_mb": 50,
        "max_project_mb": 100,
        "persistent_projects": True,
        "human_review_studio": True,
        "figure_crop_dpi": "216-300",
    }


app.include_router(session_router)
app.include_router(projects_router)
app.include_router(studio_router)

app.mount(
    "/",
    StaticFiles(directory=PWA_DIR, html=True),
    name="pwa",
)
