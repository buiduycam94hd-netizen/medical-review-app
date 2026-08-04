"""Schemas used to prepare source material for AI synthesis."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SourceChunk(BaseModel):
    """A traceable text chunk derived from one source PDF."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str = Field(min_length=1)
    source_file: str = Field(min_length=1)
    page_numbers: list[int] = Field(min_length=1)
    text: str = Field(min_length=1)
    character_count: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_character_count(self) -> "SourceChunk":
        actual = len(self.text)

        if self.character_count != actual:
            raise ValueError(
                f"character_count={self.character_count}, actual={actual}."
            )

        if self.page_numbers != sorted(set(self.page_numbers)):
            raise ValueError(
                "page_numbers must be unique and sorted in ascending order."
            )

        return self


class SynthesisRequest(BaseModel):
    """User intent and limits for one structured synthesis run."""

    model_config = ConfigDict(extra="forbid")

    topic: str = Field(min_length=2)
    audience: str = "Bác sĩ và nhân viên y tế"
    language: str = "vi"
    detail_level: str = "chuyên sâu"
    max_chunk_chars: int = Field(default=12000, ge=1000, le=50000)
    max_chunks: int = Field(default=240, ge=1, le=500)
    include_references: bool = True
