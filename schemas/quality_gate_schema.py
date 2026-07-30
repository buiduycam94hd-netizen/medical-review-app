"""Schemas for deterministic clinical quality-gate reports."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


Severity = Literal["info", "warning", "error"]
IssueCategory = Literal[
    "structure",
    "source_traceability",
    "numeric_consistency",
    "medication_safety",
    "privacy",
    "reference_quality",
    "figure_quality",
]


class ReviewClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1)
    section_title: str = Field(min_length=1)
    location: str = Field(min_length=1)
    text: str = Field(min_length=1)
    numeric_tokens: list[str] = Field(default_factory=list)
    high_risk: bool = False


class ClaimEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1)
    best_score: float = Field(ge=0, le=1)
    supporting_pages: list[int] = Field(default_factory=list)
    matched_numeric_tokens: list[str] = Field(default_factory=list)
    unmatched_numeric_tokens: list[str] = Field(default_factory=list)


class QualityIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1)
    severity: Severity
    category: IssueCategory
    message: str = Field(min_length=1)
    claim_id: str | None = None
    section_title: str | None = None
    page_numbers: list[int] = Field(default_factory=list)
    remediation: str | None = None


class QualityMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_claims: int = Field(ge=0)
    high_risk_claims: int = Field(ge=0)
    traceable_claims: int = Field(ge=0)
    numeric_claims: int = Field(ge=0)
    fully_supported_numeric_claims: int = Field(ge=0)
    source_coverage_ratio: float = Field(ge=0, le=1)
    numeric_support_ratio: float = Field(ge=0, le=1)
    error_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    info_count: int = Field(ge=0)


class QualityGateReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str = "0.5.0"
    passed: bool
    review_title: str
    source_file: str
    methodology_note: str
    metrics: QualityMetrics
    claims: list[ReviewClaim] = Field(default_factory=list)
    evidence: list[ClaimEvidence] = Field(default_factory=list)
    issues: list[QualityIssue] = Field(default_factory=list)
