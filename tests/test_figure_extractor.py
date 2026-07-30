"""Tests for automatic figure discovery."""

from __future__ import annotations

from services.figure_extractor import scan_pdf_figures
from tests.figure_test_utils import create_pdf_with_figure


def test_scan_pdf_figures_creates_manifest_and_candidate(tmp_path):
    pdf_path = create_pdf_with_figure(tmp_path / "source.pdf")
    output_dir = tmp_path / "workflow"

    manifest, manifest_path = scan_pdf_figures(
        pdf_path,
        output_dir,
        min_area_ratio=0.005,
    )

    assert manifest_path.exists()
    assert manifest.page_count == 1
    assert len(manifest.page_previews) == 1
    assert len(manifest.candidates) == 1

    candidate = manifest.candidates[0]
    assert candidate.kind == "embedded_image"
    assert candidate.page_number == 1
    assert candidate.suggested_caption is not None
    assert "Figure 1" in candidate.suggested_caption
    assert candidate.image_path.endswith(".png")
