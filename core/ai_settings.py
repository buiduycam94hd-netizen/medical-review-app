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


@dataclass(frozen=True, slots=True)
class AISettings:
    """Configuration for Gemini structured synthesis."""

    api_key: str | None
    model: str
    mock_ai: bool
    temperature: float
    max_chunk_chars: int
    max_chunks: int

    @classmethod
    def from_environment(cls) -> "AISettings":
        load_dotenv()

        return cls(
            api_key=os.getenv("GEMINI_API_KEY") or None,
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            mock_ai=_env_bool("MOCK_AI", True),
            temperature=float(os.getenv("GEMINI_TEMPERATURE", "0.1")),
            max_chunk_chars=int(os.getenv("MAX_CHUNK_CHARS", "12000")),
            max_chunks=int(os.getenv("MAX_SYNTHESIS_CHUNKS", "12")),
        )

    def require_api_key(self) -> str:
        if not self.api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is missing. Add it to the local .env file "
                "or run the command with --mock."
            )

        return self.api_key
