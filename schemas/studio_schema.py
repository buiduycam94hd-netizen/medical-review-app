"""Schemas for Human Review Studio, figure editing, and DOCX preflight."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from schemas.review_schema import ReviewSpec, SectionSpec


FigureStudioStatus = Literal["draft", "selected", "rejected"]
EvidenceReviewStatus = Literal[
    "unverified",
    "machine_supported",
    "user_verified",
    "rejected",
]
SectionReviewStatus = Literal[
    "needs_medical_review",
    "reviewed",
    "approved",
    "rejected",
]
PreflightSeverity = Literal["info", "warning", "error"]


class ReviewVersionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    version_number: int = Field(ge=1)
    json_path: str
    change_summary: str
    created_at_utc: str


class ReviewSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: ReviewVersionRecord
    review: ReviewSpec


class ReviewSaveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review: ReviewSpec
    change_summary: str = Field(default="Manual edit", min_length=2, max_length=300)


class ReviewActivateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_number: int = Field(ge=1)


class SectionRewriteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_index: int = Field(ge=0)
    instruction: str = Field(min_length=3, max_length=1000)
    mode: Literal["mock", "live"] = "mock"
    session_id: str | None = None
    preserve_numbers: bool = True
    preserve_citations: bool = True


class SectionRewritePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section: SectionSpec
    notes: list[str] = Field(default_factory=list)


class FigureCropCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    page_number: int = Field(ge=1)
    clip_norm: list[float] = Field(min_length=4, max_length=4)
    render_dpi: int = Field(default=240, ge=216, le=300)
    caption: str = Field(min_length=2, max_length=1000)
    source_note: str = Field(min_length=2, max_length=1000)
    alt_text: str | None = Field(default=None, max_length=1000)
    interpretation: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_clip(self) -> "FigureCropCreate":
        x0, y0, x1, y1 = self.clip_norm
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            raise ValueError(
                "clip_norm must satisfy 0 <= x0 < x1 <= 1 and "
                "0 <= y0 < y1 <= 1."
            )
        return self


class FigureCandidateSelect(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    candidate_id: str
    caption: str | None = Field(default=None, max_length=1000)
    source_note: str | None = Field(default=None, max_length=1000)
    alt_text: str | None = Field(default=None, max_length=1000)


class FigureUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    caption: str | None = Field(default=None, min_length=2, max_length=1000)
    source_note: str | None = Field(default=None, min_length=2, max_length=1000)
    alt_text: str | None = Field(default=None, max_length=1000)
    interpretation: list[str] | None = None
    status: FigureStudioStatus | None = None


class FigureRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    figure_id: str
    project_id: str
    source_id: str
    source_sha256: str = Field(min_length=64, max_length=64)
    page_number: int = Field(ge=1)
    clip_norm: list[float] = Field(min_length=4, max_length=4)
    render_dpi: int = Field(ge=72, le=600)
    image_path: str
    caption: str
    source_note: str
    alt_text: str | None = None
    interpretation: list[str] = Field(default_factory=list)
    status: FigureStudioStatus = "draft"
    created_at_utc: str
    updated_at_utc: str


class FigureView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    figure: FigureRecord
    image_url: str


class FigureInsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_index: int = Field(ge=0)
    block_index: int | None = Field(default=None, ge=0)
    width_cm: float = Field(default=15.5, gt=0, le=16.0)
    change_summary: str = Field(default="Insert selected figure", min_length=2, max_length=300)


class ScanPageView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page_number: int
    preview_url: str


class ScanCandidateView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str
    page_number: int
    clip_norm: list[float]
    caption: str | None = None
    source_note: str | None = None
    image_url: str
    area_ratio: float


class FigureScanResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    page_count: int
    pages: list[ScanPageView] = Field(default_factory=list)
    candidates: list[ScanCandidateView] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class SourceEvidenceLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    source_file: str
    source_pages: list[int] = Field(default_factory=list)
    evidence_score: float = Field(ge=0, le=1)


class ClaimProvenanceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    claim_id: str
    section_title: str
    claim_text: str
    source_links: list[SourceEvidenceLink] = Field(default_factory=list)
    status: EvidenceReviewStatus = "unverified"
    reviewer_note: str | None = None
    reviewed_at_utc: str | None = None


class ClaimProvenanceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: EvidenceReviewStatus
    reviewer_note: str | None = Field(default=None, max_length=2000)


class SectionApprovalRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    section_index: int = Field(ge=0)
    section_title: str
    status: SectionReviewStatus = "needs_medical_review"
    reviewer_note: str | None = None
    reviewed_at_utc: str | None = None


class SectionApprovalUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_index: int = Field(ge=0)
    section_title: str = Field(min_length=1, max_length=500)
    status: SectionReviewStatus
    reviewer_note: str | None = Field(default=None, max_length=2000)


class PreflightIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    severity: PreflightSeverity
    category: str
    message: str
    section_title: str | None = None
    remediation: str | None = None


class PreflightReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str = "0.9.0"
    passed: bool
    draft_only: bool
    review_version: int
    issue_count: int = Field(ge=0)
    error_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    checks: dict[str, int | float | bool] = Field(default_factory=dict)
    issues: list[PreflightIssue] = Field(default_factory=list)


class PreflightRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strict: bool = False


class ExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strict: bool = False
    allow_draft: bool = False


class ExportResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preflight: PreflightReport
    download_url: str | None = None
    output_name: str | None = None
    renderer_warnings: list[str] = Field(default_factory=list)
    verification: dict[str, int | bool] = Field(default_factory=dict)
