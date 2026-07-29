"""Workspace utilities for temporary document-processing files."""

from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path


def safe_name(value: str, fallback: str = "document") -> str:
    """Convert an arbitrary string into a filesystem-safe name."""
    value = value.strip()
    value = re.sub(r"[^\w\-. ]+", "_", value, flags=re.UNICODE)
    value = re.sub(r"\s+", "_", value)
    value = value.strip("._")
    return value or fallback


def create_workspace(
    base_dir: str | Path,
    source_name: str,
    suffix: str | None = None,
) -> Path:
    """Create and return a unique workspace directory."""
    root = Path(base_dir)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    label = safe_name(Path(source_name).stem)

    if suffix:
        label = f"{label}_{safe_name(suffix)}"

    workspace = root / f"{stamp}_{label}"
    workspace.mkdir(parents=True, exist_ok=False)
    return workspace


def remove_workspace(workspace: str | Path) -> None:
    """Delete a workspace directory if it exists."""
    path = Path(workspace)

    if path.exists():
        shutil.rmtree(path)
