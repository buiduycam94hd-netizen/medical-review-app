"""Thread-safe in-memory job state for the local PWA beta."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

JobStatus = Literal["queued", "running", "completed", "failed"]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str
    status: JobStatus
    stage: str
    progress: int = Field(ge=0, le=100)
    message: str
    created_at_utc: str
    updated_at_utc: str
    error: str | None = None
    quality_passed: bool | None = None
    metrics: dict[str, int | float] = Field(default_factory=dict)
    downloads: dict[str, str] = Field(default_factory=dict)


class JobStore:
    def __init__(self) -> None:
        self._lock = RLock()
        self._jobs: dict[str, JobSnapshot] = {}
        self._artifacts: dict[str, dict[str, Path]] = {}

    def create(self) -> JobSnapshot:
        now = utc_now()
        snapshot = JobSnapshot(
            job_id=uuid4().hex,
            status="queued",
            stage="queued",
            progress=0,
            message="Đã tiếp nhận yêu cầu.",
            created_at_utc=now,
            updated_at_utc=now,
        )
        with self._lock:
            self._jobs[snapshot.job_id] = snapshot
            self._artifacts[snapshot.job_id] = {}
        return snapshot.model_copy(deep=True)

    def get(self, job_id: str) -> JobSnapshot | None:
        with self._lock:
            snapshot = self._jobs.get(job_id)
            return snapshot.model_copy(deep=True) if snapshot else None

    def update(self, job_id: str, **changes: object) -> JobSnapshot:
        with self._lock:
            current = self._jobs.get(job_id)
            if current is None:
                raise KeyError(f"Unknown job: {job_id}")
            payload = current.model_dump()
            payload.update(changes)
            payload["updated_at_utc"] = utc_now()
            updated = JobSnapshot.model_validate(payload)
            self._jobs[job_id] = updated
            return updated.model_copy(deep=True)

    def set_artifacts(self, job_id: str, artifacts: dict[str, str | Path]) -> None:
        with self._lock:
            if job_id not in self._jobs:
                raise KeyError(f"Unknown job: {job_id}")
            self._artifacts[job_id] = {
                name: Path(path).resolve() for name, path in artifacts.items()
            }

    def artifact_path(self, job_id: str, artifact_name: str) -> Path | None:
        with self._lock:
            return self._artifacts.get(job_id, {}).get(artifact_name)


JOB_STORE = JobStore()
