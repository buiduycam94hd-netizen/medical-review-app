"""Hierarchical chapter synthesis for Medical Review App v1.1."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from core.language_policy import append_language_policy
from schemas.chapter_synthesis_schema import (
    ChapterDraft,
    ChapterPlan,
    ChapterPlanItem,
    ChunkEvidence,
    CoverageReport,
    EvidenceUnit,
    ReviewBundle,
    SourceRegistryItem,
)
from schemas.review_schema import InfoBoxBlock, ParagraphBlock, ReviewSpec, SectionSpec
from schemas.synthesis_request_schema import SourceChunk, SynthesisRequest
from services.gemini_client import StructuredAIClient
from services.prompt_loader import load_prompt, render_prompt


_DETAIL_PROFILES: dict[str, tuple[int, int, int]] = {
    "tóm tắt": (3500, 5, 7),
    "tom tat": (3500, 5, 7),
    "brief": (3500, 5, 7),
    "tiêu chuẩn": (6500, 7, 10),
    "tieu chuan": (6500, 7, 10),
    "standard": (6500, 7, 10),
    "chuyên sâu": (10000, 9, 14),
    "chuyen sau": (10000, 9, 14),
    "deep": (10000, 9, 14),
}


def detail_profile(detail_level: str) -> tuple[int, int, int]:
    """Return target words and chapter count range for a detail level."""
    key = " ".join(detail_level.lower().strip().split())
    return _DETAIL_PROFILES.get(key, (6500, 7, 10))


def estimate_word_count(draft: ChapterDraft) -> int:
    """Estimate natural-language word count without serializing metadata."""
    values: list[str] = []

    def append_block(block) -> None:
        for field in ("text", "bold_text", "label", "title", "caption"):
            value = getattr(block, field, None)
            if isinstance(value, str):
                values.append(value)
        headers = getattr(block, "headers", None)
        rows = getattr(block, "rows", None)
        if isinstance(headers, list):
            values.extend(str(item) for item in headers)
        if isinstance(rows, list):
            for row in rows:
                values.extend(str(item) for item in row)

    for block in draft.blocks:
        append_block(block)
    for subsection in draft.subsections:
        values.append(subsection.title)
        for block in subsection.blocks:
            append_block(block)

    return len(re.findall(r"\b\w+\b", " ".join(values), flags=re.UNICODE))


class HierarchicalSynthesisService:
    """Plan chapters, extract evidence, and draft each chapter independently."""

    def __init__(
        self,
        client: StructuredAIClient,
        prompt_dir: str | Path,
        temperature: float = 0.1,
    ) -> None:
        self.client = client
        self.prompt_dir = Path(prompt_dir)
        self.temperature = temperature

    def create_chapter_plan(
        self,
        *,
        request: SynthesisRequest,
        source_catalog: list[dict[str, object]],
    ) -> ChapterPlan:
        target_words, min_chapters, max_chapters = detail_profile(
            request.detail_level
        )
        template = load_prompt(self.prompt_dir, "chapter_plan.txt")
        prompt = render_prompt(
            template,
            topic=request.topic,
            audience=request.audience,
            language=request.language,
            detail_level=request.detail_level,
            target_total_words=target_words,
            min_chapters=min_chapters,
            max_chapters=max_chapters,
            source_catalog_json=json.dumps(
                source_catalog,
                ensure_ascii=False,
                indent=2,
            ),
        )
        prompt = append_language_policy(prompt, request.language)
        raw = self.client.generate_structured(
            prompt,
            ChapterPlan,
            temperature=self.temperature,
        )
        return self._normalize_plan(
            raw,
            target_words=target_words,
            min_chapters=min_chapters,
            max_chapters=max_chapters,
        )

    @staticmethod
    def _normalize_plan(
        plan: ChapterPlan,
        *,
        target_words: int,
        min_chapters: int,
        max_chapters: int,
    ) -> ChapterPlan:
        chapters = plan.chapters[:max_chapters]
        warnings = list(plan.warnings)

        if len(chapters) < min_chapters:
            warnings.append(
                "Dàn ý có ít chương hơn cấu hình mong muốn; hệ thống giữ nguyên "
                "để tránh tạo chương không được nguồn hỗ trợ."
            )

        current_total = sum(item.target_word_count for item in chapters)
        if current_total <= 0:
            current_total = len(chapters)

        normalized: list[ChapterPlanItem] = []
        remaining = target_words
        for index, item in enumerate(chapters, start=1):
            if index == len(chapters):
                allocated = max(200, min(4000, remaining))
            else:
                ratio = item.target_word_count / current_total
                allocated = max(200, min(4000, round(target_words * ratio)))
                remaining -= allocated
            normalized.append(
                item.model_copy(
                    update={
                        "chapter_id": f"chapter_{index:02d}",
                        "target_word_count": allocated,
                    }
                )
            )

        return ChapterPlan(
            review_title=plan.review_title,
            chapters=normalized,
            warnings=warnings,
        )

    def extract_chunk_evidence(
        self,
        *,
        request: SynthesisRequest,
        chunk: SourceChunk,
        plan: ChapterPlan,
    ) -> ChunkEvidence:
        template = load_prompt(self.prompt_dir, "evidence_extraction.txt")
        plan_payload = [
            {
                "chapter_id": item.chapter_id,
                "title": item.title,
                "purpose": item.purpose,
            }
            for item in plan.chapters
        ]
        prompt = render_prompt(
            template,
            topic=request.topic,
            audience=request.audience,
            language=request.language,
            chunk_id=chunk.chunk_id,
            source_file=chunk.source_file,
            page_numbers=", ".join(str(item) for item in chunk.page_numbers),
            chapter_plan_json=json.dumps(
                plan_payload,
                ensure_ascii=False,
                indent=2,
            ),
            chunk_text=chunk.text,
        )
        prompt = append_language_policy(prompt, request.language)
        result = self.client.generate_structured(
            prompt,
            ChunkEvidence,
            temperature=self.temperature,
        )
        valid_chapters = {item.chapter_id for item in plan.chapters}
        normalized_evidence = []
        warnings = list(result.limitations)

        for candidate in result.evidence:
            pages = [
                number for number in candidate.page_numbers
                if number in chunk.page_numbers
            ]
            chapter_ids = [
                chapter_id for chapter_id in candidate.target_chapter_ids
                if chapter_id in valid_chapters
            ]
            if not pages or not chapter_ids:
                warnings.append(
                    "Một evidence item bị loại vì trang hoặc chapter_id không hợp lệ."
                )
                continue
            normalized_evidence.append(
                candidate.model_copy(
                    update={
                        "page_numbers": sorted(set(pages)),
                        "target_chapter_ids": list(dict.fromkeys(chapter_ids)),
                    }
                )
            )

        return ChunkEvidence(
            chunk_id=chunk.chunk_id,
            source_file=chunk.source_file,
            page_numbers=chunk.page_numbers,
            evidence=normalized_evidence,
            limitations=warnings,
        )

    @staticmethod
    def materialize_evidence_units(
        *,
        chunk_result: ChunkEvidence,
        source_id: str,
    ) -> list[EvidenceUnit]:
        units: list[EvidenceUnit] = []
        for index, candidate in enumerate(chunk_result.evidence, start=1):
            digest = hashlib.sha256(
                (
                    f"{source_id}|{chunk_result.chunk_id}|{index}|"
                    f"{candidate.claim}|{candidate.page_numbers}"
                ).encode("utf-8")
            ).hexdigest()[:20]
            units.append(
                EvidenceUnit(
                    evidence_id=f"ev_{digest}",
                    chunk_id=chunk_result.chunk_id,
                    source_id=source_id,
                    source_file=chunk_result.source_file,
                    **candidate.model_dump(),
                )
            )
        return units

    def synthesize_chapter(
        self,
        *,
        request: SynthesisRequest,
        chapter: ChapterPlanItem,
        evidence_units: list[EvidenceUnit],
    ) -> ChapterDraft:
        if not evidence_units:
            return ChapterDraft(
                chapter_id=chapter.chapter_id,
                title=chapter.title,
                blocks=[
                    InfoBoxBlock(
                        type="info_box",
                        title="Giới hạn nguồn",
                        text=(
                            "Các tài liệu được cung cấp chưa tạo ra bằng chứng "
                            "có cấu trúc cho chương này. Cần chuyên gia kiểm tra "
                            "lại nguồn trước khi bổ sung nội dung."
                        ),
                    )
                ],
                evidence_ids=[],
                warnings=["Không có EvidenceUnit cho chương này."],
            )

        template = load_prompt(self.prompt_dir, "chapter_synthesis.txt")
        prompt = render_prompt(
            template,
            topic=request.topic,
            audience=request.audience,
            language=request.language,
            detail_level=request.detail_level,
            chapter_id=chapter.chapter_id,
            chapter_title=chapter.title,
            chapter_purpose=chapter.purpose,
            target_word_count=chapter.target_word_count,
            required_topics="; ".join(chapter.required_topics),
            evidence_units_json=json.dumps(
                [item.model_dump(mode="json") for item in evidence_units],
                ensure_ascii=False,
                indent=2,
            ),
        )
        prompt = append_language_policy(prompt, request.language)
        raw = self.client.generate_structured(
            prompt,
            ChapterDraft,
            temperature=self.temperature,
        )
        valid_ids = {item.evidence_id for item in evidence_units}
        used_ids = [item for item in raw.evidence_ids if item in valid_ids]
        warnings = list(raw.warnings)
        if len(used_ids) != len(raw.evidence_ids):
            warnings.append("Đã loại evidence_id không tồn tại khỏi chapter draft.")
        normalized = raw.model_copy(
            update={
                "chapter_id": chapter.chapter_id,
                "title": chapter.title,
                "evidence_ids": list(dict.fromkeys(used_ids)),
                "warnings": warnings,
            }
        )
        actual_words = estimate_word_count(normalized)
        minimum_expected = round(chapter.target_word_count * 0.45)
        if actual_words < minimum_expected and len(evidence_units) >= 3:
            expansion_template = load_prompt(
                self.prompt_dir,
                "chapter_expansion.txt",
            )
            expansion_prompt = render_prompt(
                expansion_template,
                topic=request.topic,
                audience=request.audience,
                language=request.language,
                detail_level=request.detail_level,
                chapter_id=chapter.chapter_id,
                chapter_title=chapter.title,
                target_word_count=chapter.target_word_count,
                current_word_count=actual_words,
                current_draft_json=normalized.model_dump_json(indent=2),
                evidence_units_json=json.dumps(
                    [item.model_dump(mode="json") for item in evidence_units],
                    ensure_ascii=False,
                    indent=2,
                ),
            )
            try:
                expansion_prompt = append_language_policy(
                    expansion_prompt,
                    request.language,
                )
                expanded_raw = self.client.generate_structured(
                    expansion_prompt,
                    ChapterDraft,
                    temperature=self.temperature,
                )
                expanded_ids = [
                    item for item in expanded_raw.evidence_ids
                    if item in valid_ids
                ]
                expanded = expanded_raw.model_copy(
                    update={
                        "chapter_id": chapter.chapter_id,
                        "title": chapter.title,
                        "evidence_ids": list(dict.fromkeys(expanded_ids)),
                        "warnings": list(expanded_raw.warnings),
                    }
                )
                expanded_words = estimate_word_count(expanded)
                if expanded_words > actual_words:
                    normalized = expanded
                    actual_words = expanded_words
                else:
                    normalized.warnings.append(
                        "Lần mở rộng không dài hơn bản đầu nên không được sử dụng."
                    )
            except Exception as exc:
                normalized.warnings.append(
                    "Không thể mở rộng chương; giữ bản đầu. "
                    f"Lỗi: {type(exc).__name__}."
                )

        if actual_words < minimum_expected:
            normalized.warnings.append(
                "Chương ngắn hơn mục tiêu vì mô hình hoặc bằng chứng nguồn không "
                f"đủ: {actual_words}/{chapter.target_word_count} từ."
            )
        return normalized

    @staticmethod
    def assemble_review_bundle(
        *,
        request: SynthesisRequest,
        source_registry: list[SourceRegistryItem],
        plan: ChapterPlan,
        evidence_units: list[EvidenceUnit],
        chapters: list[ChapterDraft],
        coverage: CoverageReport,
        references: list[str],
        warnings: list[str] | None = None,
    ) -> ReviewBundle:
        sections: list[SectionSpec] = []
        for chapter in chapters:
            sections.append(
                SectionSpec(
                    title=chapter.title,
                    level=1,
                    blocks=chapter.blocks,
                )
            )
            for subsection in chapter.subsections:
                sections.append(
                    SectionSpec(
                        title=subsection.title,
                        level=max(2, subsection.level),
                        blocks=subsection.blocks,
                    )
                )

        if not sections:
            sections = [
                SectionSpec(
                    title="Giới hạn nguồn",
                    level=1,
                    blocks=[
                        ParagraphBlock(
                            type="paragraph",
                            text="Không tạo được chương từ nguồn đã cung cấp.",
                        )
                    ],
                )
            ]

        review_spec = ReviewSpec(
            title=plan.review_title,
            subtitle=(
                f"Tổng hợp theo chương — mức độ {request.detail_level}"
            ),
            short_title=plan.review_title[:80],
            sections=sections,
            references=references,
        )
        bundle_warnings = list(warnings or [])
        bundle_warnings.extend(plan.warnings)
        for chapter in chapters:
            bundle_warnings.extend(
                f"{chapter.title}: {item}" for item in chapter.warnings
            )
        return ReviewBundle(
            topic=request.topic,
            source_registry=source_registry,
            chapter_plan=plan,
            evidence_units=evidence_units,
            chapters=chapters,
            coverage=coverage,
            review_spec=review_spec,
            warnings=list(dict.fromkeys(bundle_warnings)),
        )


def build_source_catalog(
    *,
    registry: list[SourceRegistryItem],
    chunks: list[SourceChunk],
    max_prompt_characters: int = 60000,
) -> list[dict[str, object]]:
    """Build a compact but broadly sampled catalog for chapter planning."""
    grouped: dict[str, list[SourceChunk]] = {}
    for chunk in chunks:
        grouped.setdefault(chunk.source_file, []).append(chunk)

    result: list[dict[str, object]] = []
    remaining = max_prompt_characters
    for source in registry:
        source_chunks = grouped.get(source.source_file, [])
        snippets: list[dict[str, object]] = []
        if source_chunks:
            sample_indexes = sorted(
                set(
                    round(index * (len(source_chunks) - 1) / min(11, len(source_chunks) - 1))
                    if len(source_chunks) > 1
                    else 0
                    for index in range(min(12, len(source_chunks)))
                )
            )
            for index in sample_indexes:
                chunk = source_chunks[index]
                snippet = " ".join(chunk.text.split())[:600]
                if remaining <= 0:
                    break
                remaining -= len(snippet)
                snippets.append(
                    {
                        "chunk_id": chunk.chunk_id,
                        "pages": chunk.page_numbers,
                        "snippet": snippet,
                    }
                )
        result.append(
            {
                **source.model_dump(mode="json"),
                "chunk_count": len(source_chunks),
                "sampled_chunks": snippets,
            }
        )
    return result


def build_coverage_report(
    *,
    source_registry: list[SourceRegistryItem],
    chunks: list[SourceChunk],
    processed_chunks: list[SourceChunk],
    evidence_units: list[EvidenceUnit],
    chapters_planned: int,
    chapters_completed: int,
    warnings: list[str] | None = None,
) -> CoverageReport:
    chunks_by_source = Counter(item.source_file for item in chunks)
    processed_by_source = Counter(item.source_file for item in processed_chunks)
    evidence_chunks = {item.chunk_id for item in evidence_units}
    total_pages = sum(item.page_count for item in source_registry)
    return CoverageReport(
        total_sources=len(source_registry),
        total_pages=total_pages,
        text_pages=sum(item.text_page_count for item in source_registry),
        total_chunks=len(chunks),
        processed_chunks=len(processed_chunks),
        omitted_chunks=max(0, len(chunks) - len(processed_chunks)),
        chunks_with_evidence=len(evidence_chunks),
        evidence_units=len(evidence_units),
        chapters_planned=chapters_planned,
        chapters_completed=chapters_completed,
        chunks_by_source=dict(chunks_by_source),
        processed_by_source=dict(processed_by_source),
        warnings=list(warnings or []),
    )
