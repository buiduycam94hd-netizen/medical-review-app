"""Runtime-only settings for local and protected LAN operation."""

from __future__ import annotations

import os
from dataclasses import dataclass


_TRUE_VALUES = {"1", "true", "yes", "on"}
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


@dataclass(frozen=True, slots=True)
class RuntimeSettings:
    """Configuration that must never contain medical document content."""

    host: str = "127.0.0.1"
    port: int = 8000
    require_access_token: bool = False
    access_token: str | None = None
    log_level: str = "INFO"

    @classmethod
    def from_environment(cls) -> "RuntimeSettings":
        host = os.getenv("MEDREVIEW_HOST", "127.0.0.1").strip()
        port_text = os.getenv("MEDREVIEW_PORT", "8000").strip()
        require_token = (
            os.getenv("MEDREVIEW_REQUIRE_TOKEN", "false").strip().lower()
            in _TRUE_VALUES
        )
        token = os.getenv("MEDREVIEW_ACCESS_TOKEN") or None
        log_level = os.getenv("MEDREVIEW_LOG_LEVEL", "INFO").strip().upper()

        try:
            port = int(port_text)
        except ValueError as exc:
            raise ValueError("MEDREVIEW_PORT must be an integer.") from exc

        settings = cls(
            host=host,
            port=port,
            require_access_token=require_token,
            access_token=token,
            log_level=log_level,
        )
        settings.validate()
        return settings

    @property
    def is_loopback(self) -> bool:
        return self.host.lower() in _LOOPBACK_HOSTS

    def validate(self) -> None:
        if not 1 <= self.port <= 65535:
            raise ValueError("Runtime port must be between 1 and 65535.")

        if self.log_level not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
            raise ValueError("MEDREVIEW_LOG_LEVEL is not supported.")

        if self.require_access_token:
            if self.access_token is None or len(self.access_token) < 16:
                raise ValueError(
                    "Protected access requires MEDREVIEW_ACCESS_TOKEN with "
                    "at least 16 characters."
                )

        if not self.is_loopback and not self.require_access_token:
            raise ValueError(
                "Non-loopback hosting requires protected access. Use --lan "
                "with a session token."
            )
