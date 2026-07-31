"""Schemas for release diagnostics and DOCX audit manifests."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


DiagnosticStatus = Literal["pass", "warning", "error"]


class DiagnosticCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1)
    status: DiagnosticStatus
    message: str = Field(min_length=1)


class ReleaseDiagnosticReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    app_version: str
    release_channel: str
    passed: bool
    strict: bool
    error_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    checks: list[DiagnosticCheck] = Field(default_factory=list)


class DocxAuditManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    sha256: str
    file_size_bytes: int = Field(ge=0)
    zip_integrity_ok: bool
    opened_with_python_docx: bool
    paragraph_count: int = Field(ge=0)
    heading_count: int = Field(ge=0)
    table_count: int = Field(ge=0)
    inline_shape_count: int = Field(ge=0)
    section_count: int = Field(ge=0)
    image_relationship_count: int = Field(ge=0)
    passed: bool
