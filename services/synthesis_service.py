"""Orchestrate chunk summarization and final review synthesis."""

from __future__ import annotations

import json
from pathlib import Path

from schemas.source_document_schema import PDFInspectionReport
from schemas.synthesis_request_schema import SynthesisRequest
from schemas.synthesis_result_schema import ChunkSummary, GeneratedReview
from services.document_chunker import chunk_pdf_report, limit_chunks
from services.gemini_client import StructuredAIClient
from services.prompt_loader import load_prompt, render_prompt


class SynthesisService:
    """Create a validated GeneratedReview from a PDF inspection report."""

    def __init__(
        self,
        client: StructuredAIClient,
        prompt_dir: str | Path,
        temperature: float = 0.1,
    ) -> None:
        self.client = client
        self.prompt_dir = Path(prompt_dir)
        self.temperature = temperature

    def summarize_chunks(
        self,
        report: PDFInspectionReport,
        request: SynthesisRequest,
    ) -> tuple[list[ChunkSummary], bool]:
        chunks = chunk_pdf_report(
            report,
            max_chars=request.max_chunk_chars,
        )
        selected, truncated = limit_chunks(chunks, request.max_chunks)
        template = load_prompt(self.prompt_dir, "source_summary.txt")
        summaries: list[ChunkSummary] = []

        for chunk in selected:
            prompt = render_prompt(
                template,
                chunk_id=chunk.chunk_id,
                source_file=chunk.source_file,
                page_numbers=", ".join(
                    str(number) for number in chunk.page_numbers
                ),
                chunk_text=chunk.text,
                topic=request.topic,
                audience=request.audience,
                language=request.language,
            )
            summaries.append(
                self.client.generate_structured(
                    prompt,
                    ChunkSummary,
                    temperature=self.temperature,
                )
            )

        return summaries, truncated

    def synthesize_review(
        self,
        report: PDFInspectionReport,
        request: SynthesisRequest,
        summaries: list[ChunkSummary],
        chunks_truncated: bool,
    ) -> GeneratedReview:
        template = load_prompt(self.prompt_dir, "review_synthesis.txt")
        summaries_json = json.dumps(
            [summary.model_dump() for summary in summaries],
            ensure_ascii=False,
            indent=2,
        )
        prompt = render_prompt(
            template,
            topic=request.topic,
            audience=request.audience,
            language=request.language,
            detail_level=request.detail_level,
            source_file=report.metadata.file_name,
            source_title=report.metadata.title or "",
            source_author=report.metadata.author or "",
            source_page_count=report.metadata.page_count,
            source_summaries_json=summaries_json,
        )
        review = self.client.generate_structured(
            prompt,
            GeneratedReview,
            temperature=self.temperature,
        )

        if chunks_truncated:
            review.warnings.append(
                "Chỉ một phần số chunk được tổng hợp do giới hạn "
                f"max_chunks={request.max_chunks}."
            )

        if not summaries:
            review.warnings.append(
                "Không có văn bản trích xuất được từ báo cáo PDF."
            )

        return review


def load_pdf_inspection_report(
    report_path: str | Path,
) -> PDFInspectionReport:
    path = Path(report_path)

    if not path.exists():
        raise FileNotFoundError(f"Inspection report not found: {path}")

    return PDFInspectionReport.model_validate_json(
        path.read_text(encoding="utf-8")
    )
