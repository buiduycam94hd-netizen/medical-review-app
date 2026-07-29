"""Tests for traceable document chunking."""

from __future__ import annotations

from schemas.source_document_schema import (
    PDFInspectionReport,
    PDFPageReport,
    SourceDocumentMetadata,
)
from services.document_chunker import chunk_pdf_report, limit_chunks


def build_report() -> PDFInspectionReport:
    metadata = SourceDocumentMetadata(
        source_path="source.pdf",
        file_name="source.pdf",
        file_size_bytes=100,
        sha256="a" * 64,
        page_count=3,
        inspected_at_utc=SourceDocumentMetadata.inspected_now(),
    )
    pages = [
        PDFPageReport(
            page_number=1,
            width_points=595,
            height_points=842,
            rotation=0,
            text="A" * 700,
            text_character_count=700,
            image_count=0,
            kind="text",
        ),
        PDFPageReport(
            page_number=2,
            width_points=595,
            height_points=842,
            rotation=0,
            text="B" * 700,
            text_character_count=700,
            image_count=0,
            kind="text",
        ),
        PDFPageReport(
            page_number=3,
            width_points=595,
            height_points=842,
            rotation=0,
            text="",
            text_character_count=0,
            image_count=1,
            kind="scanned",
        ),
    ]
    return PDFInspectionReport(
        metadata=metadata,
        document_kind="mixed",
        text_page_count=2,
        scanned_page_count=1,
        mixed_page_count=0,
        empty_page_count=0,
        total_text_character_count=1400,
        pages=pages,
    )


def test_chunk_pdf_report_preserves_pages():
    chunks = chunk_pdf_report(build_report(), max_chars=1000)

    assert len(chunks) == 2
    assert chunks[0].page_numbers == [1]
    assert chunks[1].page_numbers == [2]
    assert chunks[0].character_count == len(chunks[0].text)


def test_limit_chunks_reports_truncation():
    chunks = chunk_pdf_report(build_report(), max_chars=1000)
    selected, truncated = limit_chunks(chunks, 1)

    assert len(selected) == 1
    assert truncated is True
