"""Release information and diagnostics endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from api.app_context import PROJECT_ROOT
from core.app_version import APP_VERSION, RELEASE_CHANNEL
from schemas.release_schema import ReleaseDiagnosticReport
from services.release_diagnostics import run_release_diagnostics
from storage.database import SCHEMA_VERSION


router = APIRouter(prefix="/api/release", tags=["release"])


@router.get("/info")
def release_info() -> dict[str, object]:
    return {
        "app_version": APP_VERSION,
        "release_channel": RELEASE_CHANNEL,
        "schema_version": SCHEMA_VERSION,
        "local_first": True,
        "medical_device": False,
        "supports_identifiable_patient_data": False,
        "documents": [
            "PRIVACY.md",
            "SECURITY.md",
            "LIMITATIONS.md",
            "DATA_RETENTION.md",
        ],
    }


@router.post("/diagnostics", response_model=ReleaseDiagnosticReport)
def release_diagnostics(strict: bool = False) -> ReleaseDiagnosticReport:
    return run_release_diagnostics(PROJECT_ROOT, strict=strict, persist=True)
