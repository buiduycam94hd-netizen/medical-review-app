"""Manage manual crops, figure selection, ReviewSpec export, and DOCX QA."""

from __future__ import annotations

import json
from pathlib import Path
from collections.abc import Sequence

try:
    import fitz
except ImportError as exc:  # pragma: no cover
    raise RuntimeError(
        "PyMuPDF is not installed. Run: python -m pip install PyMuPDF"
    ) from exc

from schemas.figure_schema import FigureCandidate, FigureManifest
from schemas.review_schema import FigureBlock, ReviewSpec, SectionSpec
from services.page_renderer import (
    clamp_rect_to_page,
    relative_bbox_to_points,
    render_page,
    validate_pdf_path,
)


def load_figure_manifest(manifest_path: str | Path) -> FigureManifest:
    path = Path(manifest_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"Figure manifest not found: {path}")
    return FigureManifest.model_validate_json(path.read_text(encoding="utf-8"))


def save_figure_manifest(
    manifest: FigureManifest,
    manifest_path: str | Path,
) -> Path:
    return manifest.to_json_file(Path(manifest_path).expanduser().resolve())


def _next_manual_id(manifest: FigureManifest, page_number: int) -> str:
    prefix = f"fig-p{page_number:04d}-manual-"
    existing = [
        candidate.figure_id
        for candidate in manifest.candidates
        if candidate.figure_id.startswith(prefix)
    ]
    return f"{prefix}{len(existing) + 1:03d}"


def add_manual_crop(
    manifest_path: str | Path,
    *,
    page_number: int,
    bbox_points: Sequence[float] | None = None,
    bbox_relative: Sequence[float] | None = None,
    caption: str | None = None,
    source_note: str | None = None,
    alt_text: str | None = None,
    dpi: int = 220,
) -> FigureCandidate:
    """Crop a page region and append it to an existing manifest."""
    path = Path(manifest_path).expanduser().resolve()
    manifest = load_figure_manifest(path)
    pdf_path = validate_pdf_path(manifest.source_path)

    if (bbox_points is None) == (bbox_relative is None):
        raise ValueError("Provide exactly one of bbox_points or bbox_relative.")

    document = fitz.open(pdf_path)
    try:
        if page_number < 1 or page_number > len(document):
            raise ValueError(
                f"page_number must be between 1 and {len(document)}."
            )
        page = document[page_number - 1]
        requested_points = (
            list(bbox_points)
            if bbox_points is not None
            else relative_bbox_to_points(bbox_relative or [], page.rect)
        )
        clipped = clamp_rect_to_page(requested_points, page.rect)
        figure_id = _next_manual_id(manifest, page_number)
        output_path = path.parent / "manual_crops" / f"{figure_id}.png"
        rendered_path, clipped_bbox, pixel_width, pixel_height = render_page(
            pdf_path,
            page_number,
            output_path,
            dpi=dpi,
            clip_points=[clipped.x0, clipped.y0, clipped.x1, clipped.y1],
        )
        area_ratio = clipped.get_area() / max(1.0, page.rect.get_area())

        candidate = FigureCandidate(
            figure_id=figure_id,
            kind="manual_crop",
            source_file=manifest.source_file,
            source_sha256=manifest.source_sha256,
            page_number=page_number,
            bbox_points=clipped_bbox,
            page_width_points=float(page.rect.width),
            page_height_points=float(page.rect.height),
            pixel_width=pixel_width,
            pixel_height=pixel_height,
            area_ratio=area_ratio,
            image_path=str(rendered_path),
            caption=caption,
            source_note=(
                source_note
                or f"Nguồn: {manifest.source_file}, trang {page_number}."
            ),
            alt_text=(
                alt_text
                or f"Vùng hình trích từ {manifest.source_file}, trang {page_number}"
            ),
        )
        manifest.candidates.append(candidate)
        save_figure_manifest(manifest, path)
        return candidate
    finally:
        document.close()


def update_candidate_status(
    manifest_path: str | Path,
    figure_id: str,
    *,
    status: str,
    caption: str | None = None,
    source_note: str | None = None,
    alt_text: str | None = None,
) -> FigureCandidate:
    """Select or reject one candidate and update its publication metadata."""
    if status not in {"candidate", "selected", "rejected"}:
        raise ValueError("status must be candidate, selected, or rejected.")

    path = Path(manifest_path).expanduser().resolve()
    manifest = load_figure_manifest(path)

    for candidate in manifest.candidates:
        if candidate.figure_id != figure_id:
            continue

        candidate.status = status
        if caption is not None:
            candidate.caption = caption.strip() or None
        if source_note is not None:
            candidate.source_note = source_note.strip() or None
        if alt_text is not None:
            candidate.alt_text = alt_text.strip() or None

        if candidate.status == "selected" and not candidate.caption:
            candidate.caption = (
                candidate.suggested_caption
                or f"Hình trích từ trang {candidate.page_number}"
            )

        save_figure_manifest(manifest, path)
        return candidate

    raise KeyError(f"Figure candidate not found: {figure_id}")


def _path_relative_to_manifest(image_path: str, manifest_path: Path) -> str:
    image = Path(image_path).expanduser().resolve()
    try:
        return str(image.relative_to(manifest_path.parent))
    except ValueError:
        return str(image)


def candidate_to_figure_block(
    candidate: FigureCandidate,
    manifest_path: str | Path,
    *,
    width_cm: float = 15.5,
) -> FigureBlock:
    """Convert a selected candidate into the stable DOCX FigureBlock."""
    if candidate.status != "selected":
        raise ValueError(
            f"Candidate {candidate.figure_id} must be selected before export."
        )
    if not candidate.caption:
        raise ValueError(f"Candidate {candidate.figure_id} has no caption.")

    manifest = Path(manifest_path).expanduser().resolve()
    return FigureBlock(
        type="figure",
        path=_path_relative_to_manifest(candidate.image_path, manifest),
        caption=candidate.caption,
        source_note=candidate.source_note,
        width_cm=width_cm,
        alt_text=candidate.alt_text,
        required=True,
    )


def build_selected_figure_review(
    manifest_path: str | Path,
    *,
    title: str = "Kiểm tra hình minh họa",
    include_all: bool = False,
) -> ReviewSpec:
    """Build a QA ReviewSpec containing selected figures from a manifest."""
    path = Path(manifest_path).expanduser().resolve()
    manifest = load_figure_manifest(path)
    selected = [
        candidate
        for candidate in manifest.candidates
        if include_all or candidate.status == "selected"
    ]

    if not selected:
        raise ValueError("No selected figures are available for DOCX export.")

    blocks = []
    for candidate in selected:
        working = candidate.model_copy(deep=True)
        if include_all and working.status != "selected":
            working.status = "selected"
            working.caption = (
                working.caption
                or working.suggested_caption
                or f"Hình trích từ trang {working.page_number}"
            )
        blocks.append(candidate_to_figure_block(working, path))

    return ReviewSpec(
        title=title,
        subtitle=(
            f"Nguồn: {manifest.source_file} — kiểm tra trước khi đưa vào review"
        ),
        sections=[
            SectionSpec(
                title="HÌNH ĐƯỢC CHỌN",
                level=1,
                blocks=blocks,
            )
        ],
        references=[],
    )


def export_figure_block_json(
    manifest_path: str | Path,
    figure_id: str,
    output_path: str | Path,
) -> Path:
    """Export one selected candidate as a FigureBlock JSON snippet."""
    manifest_path = Path(manifest_path).expanduser().resolve()
    manifest = load_figure_manifest(manifest_path)
    candidate = next(
        (item for item in manifest.candidates if item.figure_id == figure_id),
        None,
    )
    if candidate is None:
        raise KeyError(f"Figure candidate not found: {figure_id}")

    block = candidate_to_figure_block(candidate, manifest_path)
    output = Path(output_path).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(block.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return output
