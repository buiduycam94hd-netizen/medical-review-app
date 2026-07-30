"""Ephemeral in-memory Gemini API keys for BYOK sessions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import uuid4


@dataclass(slots=True)
class SecretEntry:
    api_key: str
    expires_at: datetime


class SessionSecretStore:
    """Keep API keys in RAM only and remove them after expiry or use."""

    def __init__(self, ttl_minutes: int = 30) -> None:
        if ttl_minutes < 1:
            raise ValueError("ttl_minutes must be positive.")

        self.ttl = timedelta(minutes=ttl_minutes)
        self._lock = RLock()
        self._entries: dict[str, SecretEntry] = {}

    def put(self, api_key: str) -> tuple[str, str]:
        cleaned = api_key.strip()

        if len(cleaned) < 10:
            raise ValueError("Gemini API key is too short.")

        session_id = uuid4().hex
        expires_at = datetime.now(timezone.utc) + self.ttl

        with self._lock:
            self._purge_locked()
            self._entries[session_id] = SecretEntry(
                api_key=cleaned,
                expires_at=expires_at,
            )

        return session_id, expires_at.isoformat()

    def get(self, session_id: str) -> str | None:
        with self._lock:
            self._purge_locked()
            entry = self._entries.get(session_id)
            return entry.api_key if entry else None

    def pop(self, session_id: str) -> str | None:
        with self._lock:
            self._purge_locked()
            entry = self._entries.pop(session_id, None)
            return entry.api_key if entry else None

    def delete(self, session_id: str) -> bool:
        with self._lock:
            return self._entries.pop(session_id, None) is not None

    def purge_expired(self) -> int:
        with self._lock:
            before = len(self._entries)
            self._purge_locked()
            return before - len(self._entries)

    def _purge_locked(self) -> None:
        now = datetime.now(timezone.utc)
        expired = [
            session_id
            for session_id, entry in self._entries.items()
            if entry.expires_at <= now
        ]

        for session_id in expired:
            self._entries.pop(session_id, None)


SESSION_SECRETS = SessionSecretStore()
