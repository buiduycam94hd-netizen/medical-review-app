"""Split PDF page text into traceable chunks for synthesis."""

from __future__ import annotations

from collections.abc import Iterable

from schemas.source_document_schema import PDFInspectionReport
from schemas.synthesis_request_schema import SourceChunk


def _split_long_text(text: str, max_chars: int) -> list[str]:
    """Split long text near paragraph or sentence boundaries."""
    text = text.strip()

    if not text:
        return []

    if len(text) <= max_chars:
        return [text]

    pieces: list[str] = []
    remaining = text

    while len(remaining) > max_chars:
        window = remaining[:max_chars]
        cut = max(
            window.rfind("\n\n"),
            window.rfind("\n"),
            window.rfind(". "),
            window.rfind("; "),
        )

        if cut < max_chars // 2:
            cut = max_chars
        elif window[cut:cut + 2] in {". ", "; "}:
            cut += 1

        piece = remaining[:cut].strip()

        if piece:
            pieces.append(piece)

        remaining = remaining[cut:].strip()

    if remaining:
        pieces.append(remaining)

    return pieces


def chunk_pdf_report(
    report: PDFInspectionReport,
    max_chars: int = 12000,
) -> list[SourceChunk]:
    """Create chunks while preserving source file and page numbers."""
    if max_chars < 1000:
        raise ValueError("max_chars must be at least 1000.")

    segments: list[tuple[int, str]] = []

    for page in report.pages:
        if not page.text.strip():
            continue

        for piece in _split_long_text(page.text, max_chars):
            segments.append((page.page_number, piece))

    chunks: list[SourceChunk] = []
    current_parts: list[str] = []
    current_pages: list[int] = []
    current_length = 0

    def flush() -> None:
        nonlocal current_parts, current_pages, current_length

        if not current_parts:
            return

        text = "\n\n".join(current_parts).strip()
        chunk_number = len(chunks) + 1
        chunks.append(
            SourceChunk(
                chunk_id=f"chunk_{chunk_number:04d}",
                source_file=report.metadata.file_name,
                page_numbers=sorted(set(current_pages)),
                text=text,
                character_count=len(text),
            )
        )
        current_parts = []
        current_pages = []
        current_length = 0

    for page_number, segment in segments:
        separator_length = 2 if current_parts else 0
        projected = current_length + separator_length + len(segment)

        if current_parts and projected > max_chars:
            flush()

        current_parts.append(segment)
        current_pages.append(page_number)
        current_length = (
            current_length + separator_length + len(segment)
        )

    flush()
    return chunks


def limit_chunks(
    chunks: Iterable[SourceChunk],
    max_chunks: int,
) -> tuple[list[SourceChunk], bool]:
    """Return at most max_chunks and whether truncation occurred."""
    if max_chunks < 1:
        raise ValueError("max_chunks must be at least 1.")

    materialized = list(chunks)
    return materialized[:max_chunks], len(materialized) > max_chunks
