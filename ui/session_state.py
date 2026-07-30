"""Framework-neutral helpers for Streamlit session state."""

from __future__ import annotations

import hashlib
from collections.abc import MutableMapping
from typing import Any


PIPELINE_DEFAULTS: dict[str, Any] = {
    "upload_fingerprint": None,
    "uploaded_name": None,
    "uploaded_bytes": None,
    "run_paths": None,
    "source_report": None,
    "review_spec": None,
    "synthesis_warnings": [],
    "quality_report": None,
    "docx_path": None,
    "render_warnings": [],
    "last_error": None,
}


def ensure_pipeline_state(state: MutableMapping[str, Any]) -> None:
    """Populate missing pipeline keys without overwriting active values."""
    for key, value in PIPELINE_DEFAULTS.items():
        if key not in state:
            state[key] = list(value) if isinstance(value, list) else value


def reset_pipeline_state(
    state: MutableMapping[str, Any],
    *,
    keep_upload: bool = True,
) -> None:
    """Reset generated stages while optionally preserving the uploaded PDF."""
    preserved = {}

    if keep_upload:
        for key in (
            "upload_fingerprint",
            "uploaded_name",
            "uploaded_bytes",
        ):
            preserved[key] = state.get(key)

    for key, value in PIPELINE_DEFAULTS.items():
        state[key] = list(value) if isinstance(value, list) else value

    for key, value in preserved.items():
        state[key] = value


def uploaded_file_fingerprint(name: str, content: bytes) -> str:
    """Return a stable fingerprint for detecting a changed upload."""
    digest = hashlib.sha256()
    digest.update(name.encode("utf-8", errors="replace"))
    digest.update(b"\0")
    digest.update(content)
    return digest.hexdigest()
