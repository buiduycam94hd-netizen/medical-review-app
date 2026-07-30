"""Tests for page and crop rendering."""

from __future__ import annotations

from services.page_renderer import render_page
from tests.figure_test_utils import create_pdf_with_figure


def test_render_page_and_clip(tmp_path):
    pdf_path = create_pdf_with_figure(tmp_path / "source.pdf")
    page_output = tmp_path / "page.png"
    crop_output = tmp_path / "crop.png"

    _, page_bbox, page_width, page_height = render_page(
        pdf_path,
        1,
        page_output,
        dpi=120,
    )
    _, crop_bbox, crop_width, crop_height = render_page(
        pdf_path,
        1,
        crop_output,
        dpi=120,
        clip_points=[80, 130, 515, 385],
    )

    assert page_output.exists()
    assert crop_output.exists()
    assert page_bbox == [0.0, 0.0, 595.0, 842.0]
    assert crop_bbox == [80.0, 130.0, 515.0, 385.0]
    assert page_width > crop_width
    assert page_height > crop_height
