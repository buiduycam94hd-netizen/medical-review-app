"""Schemas for PDF figure discovery, cropping, selection, and export."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


FigureKind = Literal["embedded_image", "manual_crop"]
FigureStatus = Literal["candidate", "selected", "rejected"]


class PagePreview(BaseModel):
    """Rendered preview of one PDF page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1)
    width_points: float = Field(gt=0)
    height_points: float = Field(gt=0)
    image_path: str = Field(min_length=1)
    dpi: int = Field(ge=72, le=600)


class FigureCandidate(BaseModel):
    """A traceable figure candidate derived from a source PDF page."""

    model_config = ConfigDict(extra="forbid")

    figure_id: str = Field(min_length=1)
    kind: FigureKind
    source_file: str = Field(min_length=1)
    source_sha256: str = Field(min_length=64, max_length=64)
    page_number: int = Field(ge=1)
    bbox_points: list[float] = Field(min_length=4, max_length=4)
    page_width_points: float = Field(gt=0)
    page_height_points: float = Field(gt=0)
    pixel_width: int = Field(gt=0)
    pixel_height: int = Field(gt=0)
    area_ratio: float = Field(gt=0, le=1)
    image_path: str = Field(min_length=1)
    xref: int | None = Field(default=None, ge=0)
    digest_md5: str | None = None
    suggested_caption: str | None = None
    caption: str | None = None
    source_note: str | None = None
    alt_text: str | None = None
    status: FigureStatus = "candidate"
    notes: list[str] = Field(default_factory=list)

    @field_validator("source_sha256")
    @classmethod
    def validate_sha256(cls, value: str) -> str:
        lowered = value.lower()
        if any(character not in "0123456789abcdef" for character in lowered):
            raise ValueError("source_sha256 must be hexadecimal.")
        return lowered

    @field_validator("digest_md5")
    @classmethod
    def validate_md5(cls, value: str | None) -> str | None:
        if value is None:
            return None
        lowered = value.lower()
        if len(lowered) != 32:
            raise ValueError("digest_md5 must contain 32 hexadecimal characters.")
        if any(character not in "0123456789abcdef" for character in lowered):
            raise ValueError("digest_md5 must be hexadecimal.")
        return lowered

    @model_validator(mode="after")
    def validate_bbox(self) -> "FigureCandidate":
        x0, y0, x1, y1 = self.bbox_points
        if not (0 <= x0 < x1 <= self.page_width_points):
            raise ValueError("bbox x coordinates must be inside the page.")
        if not (0 <= y0 < y1 <= self.page_height_points):
            raise ValueError("bbox y coordinates must be inside the page.")
        return self


class FigureManifest(BaseModel):
    """Complete figure workflow state for one PDF."""

    model_config = ConfigDict(extra="forbid")

    source_path: str = Field(min_length=1)
    source_file: str = Field(min_length=1)
    source_sha256: str = Field(min_length=64, max_length=64)
    page_count: int = Field(ge=1)
    created_at_utc: str
    page_previews: list[PagePreview] = Field(default_factory=list)
    candidates: list[FigureCandidate] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def created_now(cls) -> str:
        return datetime.now(timezone.utc).isoformat()

    @model_validator(mode="after")
    def validate_unique_ids(self) -> "FigureManifest":
        ids = [candidate.figure_id for candidate in self.candidates]
        if len(ids) != len(set(ids)):
            raise ValueError("figure_id values must be unique.")
        return self

    def to_json_file(self, output_path: str | Path) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        return path
