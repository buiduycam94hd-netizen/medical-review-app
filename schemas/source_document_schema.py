"""Pydantic models describing PDF intake results."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


PageKind = Literal["text", "scanned", "mixed", "empty"]
DocumentKind = Literal["text", "scanned", "mixed", "empty"]


class PDFPageReport(BaseModel):
    """Inspection result for one PDF page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1)
    width_points: float = Field(gt=0)
    height_points: float = Field(gt=0)
    rotation: int
    text: str = ""
    text_character_count: int = Field(ge=0)
    image_count: int = Field(ge=0)
    kind: PageKind
    thumbnail_path: str | None = None


class SourceDocumentMetadata(BaseModel):
    """Metadata and stable identifiers for a source PDF."""

    model_config = ConfigDict(extra="forbid")

    source_path: str
    file_name: str
    file_size_bytes: int = Field(ge=0)
    sha256: str = Field(min_length=64, max_length=64)
    page_count: int = Field(ge=0)
    title: str | None = None
    author: str | None = None
    subject: str | None = None
    keywords: str | None = None
    creator: str | None = None
    producer: str | None = None
    created_at: str | None = None
    modified_at: str | None = None
    inspected_at_utc: str

    @field_validator("sha256")
    @classmethod
    def validate_sha256(cls, value: str) -> str:
        lowered = value.lower()
        if any(character not in "0123456789abcdef" for character in lowered):
            raise ValueError("sha256 must contain only hexadecimal characters.")
        return lowered

    @classmethod
    def inspected_now(cls) -> str:
        return datetime.now(timezone.utc).isoformat()


class PDFInspectionReport(BaseModel):
    """Complete PDF intake report."""

    model_config = ConfigDict(extra="forbid")

    metadata: SourceDocumentMetadata
    document_kind: DocumentKind
    text_page_count: int = Field(ge=0)
    scanned_page_count: int = Field(ge=0)
    mixed_page_count: int = Field(ge=0)
    empty_page_count: int = Field(ge=0)
    total_text_character_count: int = Field(ge=0)
    pages: list[PDFPageReport]
    warnings: list[str] = Field(default_factory=list)

    @field_validator("pages")
    @classmethod
    def validate_page_order(cls, pages: list[PDFPageReport]) -> list[PDFPageReport]:
        expected = list(range(1, len(pages) + 1))
        actual = [page.page_number for page in pages]

        if actual != expected:
            raise ValueError("Pages must be ordered consecutively from 1.")

        return pages

    def to_json_file(self, output_path: str | Path) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        return path
