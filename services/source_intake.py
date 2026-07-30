"""Inspect supported project sources without OCR."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from PIL import Image

from schemas.source_document_schema import (
    PDFInspectionReport,
    PDFPageReport,
    SourceDocumentMetadata,
)
from services.document_hasher import sha256_file
from services.pdf_parser import inspect_pdf


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".png", ".jpg", ".jpeg"}


def _non_space_count(text: str) -> int:
    return len("".join(character for character in text if not character.isspace()))


def _docx_text(path: Path) -> tuple[str, dict[str, str | None]]:
    document = Document(path)
    parts: list[str] = []

    for paragraph in document.paragraphs:
        text = paragraph.text.strip()

        if text:
            parts.append(text)

    for table in document.tables:
        for row in table.rows:
            values = [cell.text.strip() for cell in row.cells]
            if any(values):
                parts.append(" | ".join(values))

    properties = document.core_properties
    metadata = {
        "title": properties.title or None,
        "author": properties.author or None,
        "subject": properties.subject or None,
        "keywords": properties.keywords or None,
        "creator": properties.last_modified_by or None,
        "created_at": properties.created.isoformat()
        if properties.created
        else None,
        "modified_at": properties.modified.isoformat()
        if properties.modified
        else None,
    }
    return "\n".join(parts), metadata


def _inspect_docx(path: Path) -> PDFInspectionReport:
    text, metadata = _docx_text(path)
    count = _non_space_count(text)
    kind = "text" if count >= 20 else "empty"
    page = PDFPageReport(
        page_number=1,
        width_points=595,
        height_points=842,
        rotation=0,
        text=text,
        text_character_count=count,
        image_count=0,
        kind=kind,
    )
    return PDFInspectionReport(
        metadata=SourceDocumentMetadata(
            source_path=str(path),
            file_name=path.name,
            file_size_bytes=path.stat().st_size,
            sha256=sha256_file(path),
            page_count=1,
            title=metadata["title"],
            author=metadata["author"],
            subject=metadata["subject"],
            keywords=metadata["keywords"],
            creator=metadata["creator"],
            producer="python-docx",
            created_at=metadata["created_at"],
            modified_at=metadata["modified_at"],
            inspected_at_utc=SourceDocumentMetadata.inspected_now(),
        ),
        document_kind=kind,
        text_page_count=1 if kind == "text" else 0,
        scanned_page_count=0,
        mixed_page_count=0,
        empty_page_count=1 if kind == "empty" else 0,
        total_text_character_count=count,
        pages=[page],
        warnings=(
            [
                "DOCX page numbers are not available; extracted content is "
                "represented as one logical page."
            ]
            if text
            else ["No extractable text was found in the DOCX source."]
        ),
    )


def _inspect_image(path: Path) -> PDFInspectionReport:
    with Image.open(path) as image:
        image.verify()

    with Image.open(path) as image:
        width, height = image.size
        format_name = image.format or path.suffix.lstrip(".").upper()

    page = PDFPageReport(
        page_number=1,
        width_points=float(max(width, 1)),
        height_points=float(max(height, 1)),
        rotation=0,
        text="",
        text_character_count=0,
        image_count=1,
        kind="scanned",
    )
    return PDFInspectionReport(
        metadata=SourceDocumentMetadata(
            source_path=str(path),
            file_name=path.name,
            file_size_bytes=path.stat().st_size,
            sha256=sha256_file(path),
            page_count=1,
            title=path.stem,
            producer=format_name,
            inspected_at_utc=SourceDocumentMetadata.inspected_now(),
        ),
        document_kind="scanned",
        text_page_count=0,
        scanned_page_count=1,
        mixed_page_count=0,
        empty_page_count=0,
        total_text_character_count=0,
        pages=[page],
        warnings=[
            "Image sources are stored for later figure use. OCR is not "
            "enabled in v0.8, so this source does not contribute text to "
            "synthesis."
        ],
    )


def inspect_source(path: str | Path) -> PDFInspectionReport:
    """Inspect PDF, DOCX, PNG, or JPEG into the existing report schema."""
    resolved = Path(path).expanduser().resolve()

    if not resolved.exists() or not resolved.is_file():
        raise FileNotFoundError(f"Source not found: {resolved}")

    extension = resolved.suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported source type: {extension or 'unknown'}")

    if extension == ".pdf":
        return inspect_pdf(resolved, render_thumbnails=False)

    if extension == ".docx":
        return _inspect_docx(resolved)

    return _inspect_image(resolved)
