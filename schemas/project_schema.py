"""Schemas for persistent projects, sources, jobs, and artifacts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


ProjectStatus = Literal["draft", "processing", "completed", "failed"]
RetentionPolicy = Literal["keep", "24h", "7d", "after_download"]
SourceRole = Literal["primary", "supplemental"]
SourceKind = Literal[
    "guideline",
    "systematic_review",
    "trial",
    "observational_study",
    "expert_consensus",
    "other",
]
SourceStatus = Literal["uploaded", "inspected", "failed"]
JobStatus = Literal[
    "queued",
    "running",
    "completed",
    "failed",
    "cancelled",
    "interrupted",
]


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=200)
    topic: str = Field(min_length=2, max_length=300)
    audience: str = Field(default="Bác sĩ và nhân viên y tế", max_length=300)
    language: str = Field(default="vi", min_length=2, max_length=20)
    detail_level: str = Field(default="chuyên sâu", max_length=100)
    retention_policy: RetentionPolicy = "keep"


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=2, max_length=200)
    topic: str | None = Field(default=None, min_length=2, max_length=300)
    audience: str | None = Field(default=None, max_length=300)
    language: str | None = Field(default=None, min_length=2, max_length=20)
    detail_level: str | None = Field(default=None, max_length=100)
    retention_policy: RetentionPolicy | None = None


class ProjectRecord(ProjectCreate):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    status: ProjectStatus
    active_review_version: int = Field(default=0, ge=0)
    workspace_path: str
    downloaded_at_utc: str | None = None
    created_at_utc: str
    updated_at_utc: str


class SourceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    project_id: str
    original_name: str
    stored_name: str
    file_path: str
    sha256: str = Field(min_length=64, max_length=64)
    media_type: str
    extension: str
    source_kind: SourceKind = "other"
    role: SourceRole = "supplemental"
    organization: str | None = None
    publication_year: int | None = Field(default=None, ge=1800, le=2200)
    enabled: bool = True
    status: SourceStatus = "uploaded"
    size_bytes: int = Field(ge=0)
    page_count: int | None = Field(default=None, ge=0)
    metadata: dict[str, object] = Field(default_factory=dict)
    intake_json_path: str | None = None
    created_at_utc: str
    updated_at_utc: str


class SourceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: SourceRole | None = None
    source_kind: SourceKind | None = None
    organization: str | None = None
    publication_year: int | None = Field(default=None, ge=1800, le=2200)
    enabled: bool | None = None


class JobCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["mock", "live"] = "mock"
    session_id: str | None = None
    fail_on_warning: bool = False


class JobRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str
    project_id: str
    status: JobStatus
    stage: str
    progress: int = Field(ge=0, le=100)
    message: str
    error: str | None = None
    mode: Literal["mock", "live"]
    fail_on_warning: bool
    quality_passed: bool | None = None
    metrics: dict[str, int | float] = Field(default_factory=dict)
    downloads: dict[str, str] = Field(default_factory=dict)
    cancel_requested: bool = False
    created_at_utc: str
    updated_at_utc: str


class ProjectDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: ProjectRecord
    sources: list[SourceRecord] = Field(default_factory=list)
    jobs: list[JobRecord] = Field(default_factory=list)


class SessionKeyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    api_key: str = Field(min_length=10, max_length=500)


class SessionKeyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str
    expires_at_utc: str
