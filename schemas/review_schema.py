"""Pydantic schema for structured medical review documents."""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, model_validator


class ParagraphBlock(BaseModel):
    type: Literal["paragraph"]
    text: str = Field(min_length=1)
    bold: bool = False
    italic: bool = False


class BulletBlock(BaseModel):
    type: Literal["bullet"]
    bold_text: str = ""
    text: str = Field(min_length=1)


class NumberedStepBlock(BaseModel):
    type: Literal["numbered_step"]
    label: str = Field(min_length=1)
    text: str = Field(min_length=1)


class InfoBoxBlock(BaseModel):
    type: Literal["info_box"]
    text: str = Field(min_length=1)
    title: str | None = None


class TableBlock(BaseModel):
    type: Literal["table"]
    headers: list[str] = Field(min_length=1)
    rows: list[list[str]] = Field(default_factory=list)
    caption: str | None = None

    @model_validator(mode="after")
    def validate_row_width(self) -> "TableBlock":
        expected = len(self.headers)
        for index, row in enumerate(self.rows, start=1):
            if len(row) != expected:
                raise ValueError(
                    f"Table row {index} has {len(row)} cells; expected {expected}."
                )
        return self


class FigureBlock(BaseModel):
    type: Literal["figure"]
    path: str = Field(min_length=1)
    caption: str = Field(min_length=1)
    source_note: str | None = None
    width_cm: float = Field(default=15.5, gt=0, le=16.0)
    alt_text: str | None = None
    required: bool = True


BlockSpec = Annotated[
    Union[
        ParagraphBlock,
        BulletBlock,
        NumberedStepBlock,
        InfoBoxBlock,
        TableBlock,
        FigureBlock,
    ],
    Field(discriminator="type"),
]


class SectionSpec(BaseModel):
    title: str = Field(min_length=1)
    level: Literal[1, 2, 3] = 2
    blocks: list[BlockSpec] = Field(default_factory=list)


class ReviewSpec(BaseModel):
    title: str = Field(min_length=1)
    subtitle: str | None = None
    short_title: str | None = None
    author: str | None = None
    document_date: str | None = None
    sections: list[SectionSpec] = Field(min_length=1)
    references: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def set_short_title(self) -> "ReviewSpec":
        if not self.short_title:
            self.short_title = self.title[:80]
        return self
