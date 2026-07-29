"""PDF inspection and text extraction using PyMuPDF."""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    import fitz
except ImportError as exc:  # pragma: no cover
    raise RuntimeError(
        "PyMuPDF is not installed. Run: python -m pip install PyMuPDF"
    ) from exc

from schemas.source_document_schema import (
    PDFInspectionReport,
    PDFPageReport,
    SourceDocumentMetadata,
)
from services.document_hasher import sha256_file


MIN_TEXT_CHARACTERS = 20


def _clean_metadata_value(value: Any) -> str | None:
    if value is None:
        return None

    cleaned = str(value).strip()
    return cleaned or None


def _classify_page(text_character_count: int, image_count: int) -> str:
    """Classify a page using a conservative text/image heuristic."""
    if text_character_count >= MIN_TEXT_CHARACTERS and image_count > 0:
        return "mixed"

    if text_character_count >= MIN_TEXT_CHARACTERS:
        return "text"

    if image_count > 0:
        return "scanned"

    return "empty"


def _classify_document(pages: list[PDFPageReport]) -> str:
    kinds = {page.kind for page in pages}

    if not pages or kinds == {"empty"}:
        return "empty"

    if kinds <= {"text"}:
        return "text"

    if kinds <= {"scanned"}:
        return "scanned"

    return "mixed"


def _render_thumbnail(page: fitz.Page, output_path: Path, zoom: float) -> Path:
    if zoom <= 0:
        raise ValueError("thumbnail_zoom must be greater than zero.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    pixmap = page.get_pixmap(
        matrix=fitz.Matrix(zoom, zoom),
        alpha=False,
    )
    pixmap.save(str(output_path))
    return output_path


def inspect_pdf(
    pdf_path: str | Path,
    *,
    render_thumbnails: bool = False,
    thumbnail_dir: str | Path | None = None,
    max_thumbnail_pages: int | None = 20,
    thumbnail_zoom: float = 0.35,
) -> PDFInspectionReport:
    """Inspect a PDF and return text, metadata, page classes, and thumbnails."""
    path = Path(pdf_path).expanduser().resolve()

    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")

    if not path.is_file():
        raise ValueError(f"Expected a file, received: {path}")

    if path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected a .pdf file, received: {path.name}")

    if max_thumbnail_pages is not None and max_thumbnail_pages < 0:
        raise ValueError("max_thumbnail_pages must be zero, positive, or None.")

    if render_thumbnails:
        target_dir = (
            Path(thumbnail_dir).expanduser().resolve()
            if thumbnail_dir is not None
            else path.parent / f"{path.stem}_thumbnails"
        )
    else:
        target_dir = None

    warnings: list[str] = []
    page_reports: list[PDFPageReport] = []

    try:
        document = fitz.open(path)
    except Exception as exc:
        raise RuntimeError(f"Unable to open PDF: {path}") from exc

    try:
        if document.needs_pass:
            raise RuntimeError(
                "The PDF is password protected and cannot be inspected."
            )

        metadata = document.metadata or {}

        for page_index in range(len(document)):
            page = document[page_index]
            text = (page.get_text("text") or "").strip()
            text_character_count = len(
                "".join(character for character in text if not character.isspace())
            )
            image_count = len(page.get_images(full=True))
            kind = _classify_page(text_character_count, image_count)
            thumbnail_path: str | None = None

            should_render = (
                render_thumbnails
                and target_dir is not None
                and (
                    max_thumbnail_pages is None
                    or page_index < max_thumbnail_pages
                )
            )

            if should_render:
                thumbnail_file = target_dir / f"page_{page_index + 1:04d}.png"
                _render_thumbnail(page, thumbnail_file, thumbnail_zoom)
                thumbnail_path = str(thumbnail_file)

            page_reports.append(
                PDFPageReport(
                    page_number=page_index + 1,
                    width_points=float(page.rect.width),
                    height_points=float(page.rect.height),
                    rotation=int(page.rotation),
                    text=text,
                    text_character_count=text_character_count,
                    image_count=image_count,
                    kind=kind,
                    thumbnail_path=thumbnail_path,
                )
            )

        if render_thumbnails and max_thumbnail_pages is not None:
            if len(document) > max_thumbnail_pages:
                warnings.append(
                    "Thumbnail generation was limited to "
                    f"{max_thumbnail_pages} of {len(document)} pages."
                )

        text_count = sum(page.kind == "text" for page in page_reports)
        scanned_count = sum(page.kind == "scanned" for page in page_reports)
        mixed_count = sum(page.kind == "mixed" for page in page_reports)
        empty_count = sum(page.kind == "empty" for page in page_reports)
        total_text_characters = sum(
            page.text_character_count for page in page_reports
        )

        source_metadata = SourceDocumentMetadata(
            source_path=str(path),
            file_name=path.name,
            file_size_bytes=path.stat().st_size,
            sha256=sha256_file(path),
            page_count=len(document),
            title=_clean_metadata_value(metadata.get("title")),
            author=_clean_metadata_value(metadata.get("author")),
            subject=_clean_metadata_value(metadata.get("subject")),
            keywords=_clean_metadata_value(metadata.get("keywords")),
            creator=_clean_metadata_value(metadata.get("creator")),
            producer=_clean_metadata_value(metadata.get("producer")),
            created_at=_clean_metadata_value(metadata.get("creationDate")),
            modified_at=_clean_metadata_value(metadata.get("modDate")),
            inspected_at_utc=SourceDocumentMetadata.inspected_now(),
        )

        return PDFInspectionReport(
            metadata=source_metadata,
            document_kind=_classify_document(page_reports),
            text_page_count=text_count,
            scanned_page_count=scanned_count,
            mixed_page_count=mixed_count,
            empty_page_count=empty_count,
            total_text_character_count=total_text_characters,
            pages=page_reports,
            warnings=warnings,
        )
    finally:
        document.close()
