"""Schemas for Vietnamese language integrity validation and repair."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


LanguageStatus = Literal[
    "PASSED",
    "WARNING",
    "REPAIR_REQUIRED",
    "BLOCKED",
]
LanguageSeverity = Literal["warning", "error", "blocker"]


class LanguageIssue(BaseModel):
    """One privacy-safe language issue without storing source text."""

    model_config = ConfigDict(extra="forbid")

    field_path: str = Field(min_length=1)
    issue_type: str = Field(min_length=1)
    severity: LanguageSeverity
    metrics: dict[str, int | float | str] = Field(default_factory=dict)


class LanguageIntegrityReport(BaseModel):
    """Aggregate language validation result for a plan, chapter or document."""

    model_config = ConfigDict(extra="forbid")

    policy_version: str
    requested_language: str
    status: LanguageStatus
    checked_fields: int = Field(ge=0)
    passed_fields: int = Field(ge=0)
    warning_fields: int = Field(ge=0)
    failed_fields: int = Field(ge=0)
    repaired_fields: int = Field(default=0, ge=0)
    issues: list[LanguageIssue] = Field(default_factory=list)


class LanguageRepairResponse(BaseModel):
    """Structured provider response for one constrained language repair."""

    model_config = ConfigDict(extra="forbid")

    repaired_text: str = Field(min_length=1)
    changed_language_only: bool
    preserved_numbers: bool
    preserved_citations: bool
    preserved_medical_entities: bool


class LanguageRepairAudit(BaseModel):
    """Privacy-safe record for one field repair attempt."""

    model_config = ConfigDict(extra="forbid")

    field_path: str
    attempts: int = Field(ge=1)
    status: LanguageStatus
    before_fingerprint: str
    after_fingerprint: str
    invariants_preserved: bool
    model: str
    issue_types: list[str] = Field(default_factory=list)


class LanguageRepairAuditLog(BaseModel):
    """Aggregate repair audit for one generation run."""

    model_config = ConfigDict(extra="forbid")

    policy_version: str
    repairs: list[LanguageRepairAudit] = Field(default_factory=list)
