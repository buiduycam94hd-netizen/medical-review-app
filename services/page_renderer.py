"""Render complete PDF pages or clipped regions with PyMuPDF."""

from __future__ import annotations

from pathlib import Path
from collections.abc import Sequence

try:
    import fitz
except ImportError as exc:  # pragma: no cover
    raise RuntimeError(
        "PyMuPDF is not installed. Run: python -m pip install PyMuPDF"
    ) from exc


def validate_pdf_path(pdf_path: str | Path) -> Path:
    """Return an absolute PDF path after defensive validation."""
    path = Path(pdf_path).expanduser().resolve()

    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")
    if not path.is_file():
        raise ValueError(f"Expected a file, received: {path}")
    if path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected a .pdf file, received: {path.name}")

    return path


def clamp_rect_to_page(
    bbox_points: Sequence[float],
    page_rect: fitz.Rect,
) -> fitz.Rect:
    """Validate and clamp a four-value PDF-point rectangle to a page."""
    if len(bbox_points) != 4:
        raise ValueError("bbox_points must contain x0, y0, x1, y1.")

    x0, y0, x1, y1 = (float(value) for value in bbox_points)
    requested = fitz.Rect(x0, y0, x1, y1)

    if requested.is_empty or requested.is_infinite:
        raise ValueError("The requested crop rectangle is invalid.")

    clipped = requested & page_rect

    if clipped.is_empty or clipped.width < 1 or clipped.height < 1:
        raise ValueError("The crop rectangle does not overlap the page.")

    return clipped


def relative_bbox_to_points(
    bbox_relative: Sequence[float],
    page_rect: fitz.Rect,
) -> list[float]:
    """Convert a normalized 0..1 rectangle into PDF points."""
    if len(bbox_relative) != 4:
        raise ValueError("bbox_relative must contain x0, y0, x1, y1.")

    x0, y0, x1, y1 = (float(value) for value in bbox_relative)

    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError("Relative bbox values must satisfy 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1.")

    return [
        page_rect.x0 + x0 * page_rect.width,
        page_rect.y0 + y0 * page_rect.height,
        page_rect.x0 + x1 * page_rect.width,
        page_rect.y0 + y1 * page_rect.height,
    ]


def render_page(
    pdf_path: str | Path,
    page_number: int,
    output_path: str | Path,
    *,
    dpi: int = 144,
    clip_points: Sequence[float] | None = None,
) -> tuple[Path, list[float], int, int]:
    """Render one page or clipped region and return output metadata."""
    path = validate_pdf_path(pdf_path)

    if dpi < 72 or dpi > 600:
        raise ValueError("dpi must be between 72 and 600.")

    output = Path(output_path).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    document = fitz.open(path)
    try:
        if document.needs_pass:
            raise RuntimeError("The PDF is password protected.")
        if page_number < 1 or page_number > len(document):
            raise ValueError(
                f"page_number must be between 1 and {len(document)}."
            )

        page = document[page_number - 1]
        clip = (
            clamp_rect_to_page(clip_points, page.rect)
            if clip_points is not None
            else page.rect
        )
        pixmap = page.get_pixmap(dpi=dpi, alpha=False, clip=clip)
        pixmap.save(str(output))

        return (
            output,
            [float(clip.x0), float(clip.y0), float(clip.x1), float(clip.y1)],
            int(pixmap.width),
            int(pixmap.height),
        )
    finally:
        document.close()
