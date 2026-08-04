"""Environment-based AI settings for Medical Review App."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)

    if raw is None:
        return default

    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_text(name: str, default: str) -> str:
    """Return a stripped environment value or a safe non-empty default."""
    raw = os.getenv(name)
    if raw is None:
        return default
    value = raw.strip()
    return value or default


@dataclass(frozen=True, slots=True)
class AISettings:
    """Configuration for Gemini hierarchical structured synthesis."""

    api_key: str | None
    model: str
    mock_ai: bool
    temperature: float
    max_chunk_chars: int
    max_chunks: int
    max_output_tokens: int = 8192
    max_retries: int = 5
    retry_base_seconds: float = 2.0
    request_interval_seconds: float = 4.2

    @classmethod
    def from_environment(cls) -> "AISettings":
        load_dotenv()

        # MAX_SYNTHESIS_CHUNKS belonged to the v1.0 first-N truncation model.
        # v1.1 intentionally ignores it because MAX_TOTAL_CHUNKS is a safety
        # ceiling and must never silently inherit the old default of 12.
        max_chunks_raw = os.getenv("MAX_TOTAL_CHUNKS", "240")
        return cls(
            api_key=os.getenv("GEMINI_API_KEY") or None,
            model=_env_text("GEMINI_MODEL", "gemini-2.5-flash"),
            mock_ai=_env_bool("MOCK_AI", True),
            temperature=float(os.getenv("GEMINI_TEMPERATURE", "0.1")),
            max_chunk_chars=int(os.getenv("MAX_CHUNK_CHARS", "12000")),
            max_chunks=int(max_chunks_raw),
            max_output_tokens=int(_env_text("GEMINI_MAX_OUTPUT_TOKENS", "8192")),
            max_retries=int(os.getenv("GEMINI_MAX_RETRIES", "5")),
            retry_base_seconds=float(
                os.getenv("GEMINI_RETRY_BASE_SECONDS", "2.0")
            ),
            request_interval_seconds=float(
                os.getenv("GEMINI_REQUEST_INTERVAL_SECONDS", "4.2")
            ),
        )

    def require_api_key(self) -> str:
        if not self.api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is missing. Add it to the local .env file "
                "or run the command with --mock."
            )

        return self.api_key
