"""Discover raster figure candidates and create visual page crops."""

from __future__ import annotations

import re
from pathlib import Path

try:
    import fitz
except ImportError as exc:  # pragma: no cover
    raise RuntimeError(
        "PyMuPDF is not installed. Run: python -m pip install PyMuPDF"
    ) from exc

from schemas.figure_schema import FigureCandidate, FigureManifest, PagePreview
from services.document_hasher import sha256_file
from services.page_renderer import render_page, validate_pdf_path


_CAPTION_PATTERN = re.compile(
    r"^(?:figure|fig\.?|hình|sơ đồ|biểu đồ)\s*\d*[\s.:\-–—]*",
    flags=re.IGNORECASE,
)


def _overlap_ratio(a: fitz.Rect, b: fitz.Rect) -> float:
    overlap = max(0.0, min(a.x1, b.x1) - max(a.x0, b.x0))
    denominator = max(1.0, min(a.width, b.width))
    return overlap / denominator


def suggest_caption(page: fitz.Page, figure_rect: fitz.Rect) -> str | None:
    """Find a likely caption immediately below or above a figure."""
    options: list[tuple[float, str]] = []

    for block in page.get_text("blocks"):
        if len(block) < 5:
            continue

        text = str(block[4]).strip().replace("\n", " ")
        text = re.sub(r"\s+", " ", text)

        if not text or not _CAPTION_PATTERN.match(text):
            continue

        text_rect = fitz.Rect(block[:4])
        horizontal_overlap = _overlap_ratio(figure_rect, text_rect)

        if horizontal_overlap < 0.25:
            continue

        if text_rect.y0 >= figure_rect.y1:
            distance = text_rect.y0 - figure_rect.y1
        elif text_rect.y1 <= figure_rect.y0:
            distance = figure_rect.y0 - text_rect.y1 + 20
        else:
            distance = 500

        if distance <= 120:
            options.append((distance, text[:500]))

    if not options:
        return None

    options.sort(key=lambda item: item[0])
    return options[0][1]


def _candidate_id(page_number: int, occurrence: int, digest: str | None) -> str:
    suffix = digest[:8] if digest else f"{occurrence:04d}"
    return f"fig-p{page_number:04d}-i{occurrence:03d}-{suffix}"


def scan_pdf_figures(
    pdf_path: str | Path,
    output_dir: str | Path,
    *,
    render_page_previews: bool = True,
    page_dpi: int = 120,
    candidate_dpi: int = 200,
    min_area_ratio: float = 0.01,
    min_pixel_width: int = 100,
    min_pixel_height: int = 70,
) -> tuple[FigureManifest, Path]:
    """Scan a PDF for displayed raster images and render candidate crops."""
    path = validate_pdf_path(pdf_path)
    destination = Path(output_dir).expanduser().resolve()
    preview_dir = destination / "page_previews"
    candidate_dir = destination / "figure_candidates"
    destination.mkdir(parents=True, exist_ok=True)

    if not (0 < min_area_ratio <= 1):
        raise ValueError("min_area_ratio must be greater than zero and at most 1.")
    if min_pixel_width < 1 or min_pixel_height < 1:
        raise ValueError("Minimum pixel dimensions must be positive.")

    source_hash = sha256_file(path)
    previews: list[PagePreview] = []
    candidates: list[FigureCandidate] = []
    warnings: list[str] = []

    document = fitz.open(path)
    try:
        if document.needs_pass:
            raise RuntimeError("The PDF is password protected.")

        for page_index in range(len(document)):
            page_number = page_index + 1
            page = document[page_index]

            if render_page_previews:
                preview_path = preview_dir / f"page_{page_number:04d}.png"
                rendered_path, _, _, _ = render_page(
                    path,
                    page_number,
                    preview_path,
                    dpi=page_dpi,
                )
                previews.append(
                    PagePreview(
                        page_number=page_number,
                        width_points=float(page.rect.width),
                        height_points=float(page.rect.height),
                        image_path=str(rendered_path),
                        dpi=page_dpi,
                    )
                )

            image_info = page.get_image_info(hashes=True, xrefs=True)
            seen_occurrences: set[tuple[float, float, float, float, str | None]] = set()

            for occurrence, info in enumerate(image_info, start=1):
                bbox = fitz.Rect(info.get("bbox", (0, 0, 0, 0))) & page.rect

                if bbox.is_empty or bbox.is_infinite:
                    continue

                digest_bytes = info.get("digest")
                digest = (
                    digest_bytes.hex()
                    if isinstance(digest_bytes, (bytes, bytearray))
                    else None
                )
                occurrence_key = (
                    round(bbox.x0, 2),
                    round(bbox.y0, 2),
                    round(bbox.x1, 2),
                    round(bbox.y1, 2),
                    digest,
                )

                if occurrence_key in seen_occurrences:
                    continue
                seen_occurrences.add(occurrence_key)

                original_width = int(info.get("width") or 0)
                original_height = int(info.get("height") or 0)
                area_ratio = bbox.get_area() / max(1.0, page.rect.get_area())

                if original_width < min_pixel_width or original_height < min_pixel_height:
                    continue
                if area_ratio < min_area_ratio:
                    continue

                figure_id = _candidate_id(page_number, occurrence, digest)
                candidate_path = candidate_dir / f"{figure_id}.png"
                rendered_path, clipped_bbox, pixel_width, pixel_height = render_page(
                    path,
                    page_number,
                    candidate_path,
                    dpi=candidate_dpi,
                    clip_points=[bbox.x0, bbox.y0, bbox.x1, bbox.y1],
                )
                caption = suggest_caption(page, bbox)

                candidates.append(
                    FigureCandidate(
                        figure_id=figure_id,
                        kind="embedded_image",
                        source_file=path.name,
                        source_sha256=source_hash,
                        page_number=page_number,
                        bbox_points=clipped_bbox,
                        page_width_points=float(page.rect.width),
                        page_height_points=float(page.rect.height),
                        pixel_width=pixel_width,
                        pixel_height=pixel_height,
                        area_ratio=area_ratio,
                        image_path=str(rendered_path),
                        xref=int(info.get("xref") or 0),
                        digest_md5=digest,
                        suggested_caption=caption,
                        caption=caption,
                        source_note=f"Nguồn: {path.name}, trang {page_number}.",
                        alt_text=(
                            f"Hình trích từ {path.name}, trang {page_number}"
                        ),
                    )
                )

        if not candidates:
            warnings.append(
                "Không phát hiện ảnh raster đủ lớn. Hãy dùng crop thủ công cho "
                "flowchart, sơ đồ vector hoặc vùng trang cần giữ nguyên."
            )

        manifest = FigureManifest(
            source_path=str(path),
            source_file=path.name,
            source_sha256=source_hash,
            page_count=len(document),
            created_at_utc=FigureManifest.created_now(),
            page_previews=previews,
            candidates=candidates,
            warnings=warnings,
        )
        manifest_path = destination / "figure_manifest.json"
        manifest.to_json_file(manifest_path)
        return manifest, manifest_path
    finally:
        document.close()
