"""Ephemeral BYOK session endpoints."""

from fastapi import APIRouter, HTTPException

from schemas.project_schema import SessionKeyRequest, SessionKeyResponse
from services.session_secret_service import SESSION_SECRETS


router = APIRouter(prefix="/api/session", tags=["session"])


@router.post("/gemini-key", response_model=SessionKeyResponse)
def set_gemini_key(request: SessionKeyRequest) -> SessionKeyResponse:
    try:
        session_id, expires_at = SESSION_SECRETS.put(request.api_key)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return SessionKeyResponse(
        session_id=session_id,
        expires_at_utc=expires_at,
    )


@router.delete("/gemini-key/{session_id}", status_code=204)
def delete_gemini_key(session_id: str) -> None:
    SESSION_SECRETS.delete(session_id)
