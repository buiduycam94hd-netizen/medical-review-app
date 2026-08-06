"""FastAPI backend and PWA host for Medical Review App v1.1."""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from api.access_control import is_request_authorized
from api.app_context import CLEANUP_SERVICE, DATABASE
from api.routes.projects import router as projects_router
from api.routes.release import router as release_router
from api.routes.session import router as session_router
from api.routes.studio import router as studio_router
from core.ai_settings import AISettings
from core.app_version import APP_VERSION, RELEASE_CHANNEL
from core.language_policy import LANGUAGE_POLICY_VERSION
from core.runtime_settings import RuntimeSettings
from services.safe_logging import configure_safe_logging, safe_log_event
from storage.database import SCHEMA_VERSION


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PWA_DIR = PROJECT_ROOT / "web_pwa"
LOG_DIR = PROJECT_ROOT / "logs"
RUNTIME_SETTINGS = RuntimeSettings.from_environment()
configure_safe_logging(LOG_DIR, level=RUNTIME_SETTINGS.log_level)


@asynccontextmanager
async def lifespan(app: FastAPI):
    del app
    DATABASE.initialize()
    interrupted = DATABASE.mark_active_jobs_interrupted()
    deleted = CLEANUP_SERVICE.cleanup_expired()
    safe_log_event(
        "application_started",
        app_version=APP_VERSION,
        stage="startup",
        error_count=0,
        warning_count=interrupted + len(deleted),
    )
    yield
    safe_log_event(
        "application_stopped",
        app_version=APP_VERSION,
        stage="shutdown",
    )


app = FastAPI(
    title="Medical Review App API",
    version=APP_VERSION,
    description=(
        "Release candidate with hierarchical chapter synthesis, full chunk "
        "coverage reporting, Vietnamese Language Integrity Gate, persistent "
        "evidence artifacts, Human Review Studio, quality checks, and strict "
        "verified DOCX rendering."
    ),
    lifespan=lifespan,
)


@app.middleware("http")
async def security_access_and_logging(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid4().hex
    request_id = request_id[:64]
    started = time.perf_counter()
    provided_token = request.headers.get("X-MedReview-Token")

    if not is_request_authorized(
        path=request.url.path,
        provided_token=provided_token,
        settings=RUNTIME_SETTINGS,
    ):
        response = JSONResponse(
            status_code=401,
            content={"detail": "Mã truy cập LAN không hợp lệ hoặc còn thiếu."},
        )
    else:
        try:
            response = await call_next(request)
        except Exception as exc:
            safe_log_event(
                "request_failed",
                level=logging.ERROR,
                app_version=APP_VERSION,
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                exception_type=type(exc).__name__,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
            )
            raise

    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data: blob:; "
        "style-src 'self'; script-src 'self'; connect-src 'self'; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; "
        "form-action 'self'"
    )

    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"

    safe_log_event(
        "request_completed",
        app_version=APP_VERSION,
        request_id=request_id,
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
        client_host=request.client.host if request.client else None,
    )
    return response


@app.get("/api/health")
def health() -> dict[str, object]:
    settings = AISettings.from_environment()
    return {
        "status": "ok",
        "version": APP_VERSION,
        "release_channel": RELEASE_CHANNEL,
        "schema_version": SCHEMA_VERSION,
        "default_model": settings.model,
        "mock_default": settings.mock_ai,
        "max_sources": 5,
        "max_source_mb": 50,
        "max_project_mb": 100,
        "persistent_projects": True,
        "human_review_studio": True,
        "figure_crop_dpi": "216-300",
        "access_token_required": RUNTIME_SETTINGS.require_access_token,
        "privacy_safe_logging": True,
        "hardened_uploads": True,
        "hierarchical_chapter_synthesis": True,
        "transparent_chunk_coverage": True,
        "vietnamese_language_integrity_gate": True,
        "strict_language_export": True,
        "language_policy_version": LANGUAGE_POLICY_VERSION,
    }


app.include_router(session_router)
app.include_router(projects_router)
app.include_router(studio_router)
app.include_router(release_router)

app.mount(
    "/",
    StaticFiles(directory=PWA_DIR, html=True),
    name="pwa",
)
