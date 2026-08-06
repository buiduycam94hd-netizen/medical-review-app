"""Schemas for hierarchical chapter synthesis in Medical Review App v1.1."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from schemas.language_integrity_schema import LanguageIntegrityReport
from schemas.review_schema import ReviewSpec
from schemas.synthesis_result_schema import GeneratedBlockSpec, GeneratedSection


EvidenceCategory = Literal[
    "definition",
    "epidemiology",
    "pathophysiology",
    "diagnosis",
    "risk_stratification",
    "treatment",
    "medication",
    "monitoring",
    "prognosis",
    "safety",
    "special_population",
    "research_gap",
    "other",
]

EvidenceType = Literal[
    "guideline_recommendation",
    "study_result",
    "consensus_statement",
    "background_fact",
    "safety_warning",
    "other",
]


class ChapterPlanItem(BaseModel):
    """One planned output chapter."""

    model_config = ConfigDict(extra="forbid")

    chapter_id: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=2, max_length=200)
    purpose: str = Field(min_length=2, max_length=1000)
    target_word_count: int = Field(ge=200, le=4000)
    required_topics: list[str] = Field(default_factory=list, max_length=20)


class ChapterPlan(BaseModel):
    """Global plan created before any chapter is drafted."""

    model_config = ConfigDict(extra="forbid")

    review_title: str = Field(min_length=2, max_length=300)
    chapters: list[ChapterPlanItem] = Field(min_length=3, max_length=20)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_chapters(self) -> "ChapterPlan":
        identifiers = [item.chapter_id for item in self.chapters]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("chapter_id values must be unique.")
        return self

    @property
    def target_word_count(self) -> int:
        return sum(item.target_word_count for item in self.chapters)


class EvidenceCandidate(BaseModel):
    """Evidence extracted from a single source chunk before ID assignment."""

    model_config = ConfigDict(extra="forbid")

    claim: str = Field(min_length=2)
    context: str | None = None
    category: EvidenceCategory = "other"
    evidence_type: EvidenceType = "other"
    page_numbers: list[int] = Field(min_length=1)
    target_chapter_ids: list[str] = Field(min_length=1)
    quantitative_details: list[str] = Field(default_factory=list)
    recommendation_strength: str | None = None
    limitations: list[str] = Field(default_factory=list)
    high_risk: bool = False

    @model_validator(mode="after")
    def normalize_pages(self) -> "EvidenceCandidate":
        self.page_numbers = sorted(set(self.page_numbers))
        self.target_chapter_ids = list(dict.fromkeys(self.target_chapter_ids))
        return self


class ChunkEvidence(BaseModel):
    """Structured evidence extracted from one traceable chunk."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str = Field(min_length=1)
    source_file: str = Field(min_length=1)
    page_numbers: list[int] = Field(min_length=1)
    evidence: list[EvidenceCandidate] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class EvidenceUnit(EvidenceCandidate):
    """Persisted evidence unit with deterministic identity and provenance."""

    evidence_id: str = Field(min_length=8, max_length=80)
    chunk_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    source_file: str = Field(min_length=1)


class ChapterDraft(BaseModel):
    """One independently generated chapter."""

    model_config = ConfigDict(extra="forbid")

    chapter_id: str = Field(min_length=1)
    title: str = Field(min_length=2)
    blocks: list[GeneratedBlockSpec] = Field(default_factory=list)
    subsections: list[GeneratedSection] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_content(self) -> "ChapterDraft":
        if not self.blocks and not self.subsections:
            raise ValueError("A chapter draft must contain blocks or subsections.")
        self.evidence_ids = list(dict.fromkeys(self.evidence_ids))
        return self


class SourceRegistryItem(BaseModel):
    """Minimal source metadata retained in the review bundle."""

    model_config = ConfigDict(extra="forbid")

    source_id: str
    source_file: str
    source_sha256: str
    source_kind: str
    role: str
    title: str | None = None
    author: str | None = None
    organization: str | None = None
    publication_year: int | None = None
    page_count: int = Field(ge=0)
    text_page_count: int = Field(ge=0)
    text_character_count: int = Field(ge=0)


class CoverageReport(BaseModel):
    """Transparent coverage metrics for one hierarchical run."""

    model_config = ConfigDict(extra="forbid")

    total_sources: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    text_pages: int = Field(ge=0)
    total_chunks: int = Field(ge=1)
    processed_chunks: int = Field(ge=0)
    omitted_chunks: int = Field(ge=0)
    chunks_with_evidence: int = Field(ge=0)
    evidence_units: int = Field(ge=0)
    chapters_planned: int = Field(ge=1)
    chapters_completed: int = Field(ge=0)
    chunks_by_source: dict[str, int] = Field(default_factory=dict)
    processed_by_source: dict[str, int] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)

    @property
    def chunk_coverage_ratio(self) -> float:
        return self.processed_chunks / self.total_chunks if self.total_chunks else 0.0

    @property
    def evidence_chunk_ratio(self) -> float:
        return (
            self.chunks_with_evidence / self.processed_chunks
            if self.processed_chunks
            else 0.0
        )


class AICallMetric(BaseModel):
    """Privacy-safe metadata for one structured AI call."""

    model_config = ConfigDict(extra="forbid")

    operation: str
    model_type: str
    prompt_characters: int = Field(ge=0)
    attempts: int = Field(ge=1)
    duration_ms: float = Field(ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    finish_reason: str | None = None
    status: Literal["completed", "failed"] = "completed"
    error_type: str | None = None


class GenerationMetrics(BaseModel):
    """Aggregate AI usage metadata without prompts or model responses."""

    model_config = ConfigDict(extra="forbid")

    model: str
    mode: Literal["mock", "live"]
    calls: list[AICallMetric] = Field(default_factory=list)

    @property
    def total_calls(self) -> int:
        return len(self.calls)

    @property
    def total_input_tokens(self) -> int | None:
        values = [item.input_tokens for item in self.calls if item.input_tokens is not None]
        return sum(values) if values else None

    @property
    def total_output_tokens(self) -> int | None:
        values = [item.output_tokens for item in self.calls if item.output_tokens is not None]
        return sum(values) if values else None


class ReviewBundle(BaseModel):
    """Complete v1.1 synthesis artifact preserving evidence and coverage."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.1"] = "1.1"
    topic: str = Field(min_length=2)
    generated_at_utc: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    source_registry: list[SourceRegistryItem] = Field(min_length=1)
    chapter_plan: ChapterPlan
    evidence_units: list[EvidenceUnit] = Field(default_factory=list)
    chapters: list[ChapterDraft] = Field(min_length=1)
    coverage: CoverageReport
    review_spec: ReviewSpec
    language_integrity: LanguageIntegrityReport | None = None
    warnings: list[str] = Field(default_factory=list)
