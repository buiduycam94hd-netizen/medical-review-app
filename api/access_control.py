"""Access-token checks for protected LAN mode."""

from __future__ import annotations

import hmac

from core.runtime_settings import RuntimeSettings


PUBLIC_API_PATHS = {"/api/health"}


def is_request_authorized(
    *,
    path: str,
    provided_token: str | None,
    settings: RuntimeSettings,
) -> bool:
    if not settings.require_access_token:
        return True

    if path in PUBLIC_API_PATHS:
        return True

    if not path.startswith("/api/"):
        return True

    expected = settings.access_token or ""
    provided = provided_token or ""
    return bool(expected) and hmac.compare_digest(expected, provided)
