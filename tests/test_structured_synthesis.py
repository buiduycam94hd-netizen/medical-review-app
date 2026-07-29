"""Offline end-to-end test for structured synthesis."""

from __future__ import annotations

from pathlib import Path

from schemas.source_document_schema import (
    PDFInspectionReport,
    PDFPageReport,
    SourceDocumentMetadata,
)
from schemas.synthesis_request_schema import SynthesisRequest
from services.gemini_client import MockStructuredClient
from services.synthesis_service import SynthesisService


def build_report() -> PDFInspectionReport:
    metadata = SourceDocumentMetadata(
        source_path="source.pdf",
        file_name="source.pdf",
        file_size_bytes=100,
        sha256="b" * 64,
        page_count=1,
        title="Test source",
        inspected_at_utc=SourceDocumentMetadata.inspected_now(),
    )
    page = PDFPageReport(
        page_number=1,
        width_points=595,
        height_points=842,
        rotation=0,
        text=(
            "This is extractable source text for testing structured "
            "medical review synthesis."
        ),
        text_character_count=75,
        image_count=0,
        kind="text",
    )
    return PDFInspectionReport(
        metadata=metadata,
        document_kind="text",
        text_page_count=1,
        scanned_page_count=0,
        mixed_page_count=0,
        empty_page_count=0,
        total_text_character_count=75,
        pages=[page],
    )


def test_mock_structured_synthesis():
    prompt_dir = Path(__file__).resolve().parents[1] / "prompts"
    client = MockStructuredClient()
    service = SynthesisService(client, prompt_dir)
    request = SynthesisRequest(
        topic="Test review",
        max_chunk_chars=2000,
        max_chunks=5,
    )

    summaries, truncated = service.summarize_chunks(
        build_report(),
        request,
    )
    generated = service.synthesize_review(
        report=build_report(),
        request=request,
        summaries=summaries,
        chunks_truncated=truncated,
    )
    spec = generated.to_review_spec()

    assert len(summaries) == 1
    assert truncated is False
    assert spec.title == "Test review"
    assert len(spec.sections) >= 1
    assert any("MOCK MODE" in item for item in generated.warnings)
