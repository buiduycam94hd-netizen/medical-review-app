"""Tests for manual cropping, selection, export, and DOCX insertion."""

from __future__ import annotations

from zipfile import ZipFile

from renderer.docx_renderer import render_review
from services.figure_extractor import scan_pdf_figures
from services.figure_manifest_service import (
    add_manual_crop,
    build_selected_figure_review,
    export_figure_block_json,
    load_figure_manifest,
    update_candidate_status,
)
from tests.figure_test_utils import create_pdf_with_figure


def test_manual_crop_and_selection(tmp_path):
    pdf_path = create_pdf_with_figure(tmp_path / "source.pdf")
    _, manifest_path = scan_pdf_figures(pdf_path, tmp_path / "workflow")

    manual = add_manual_crop(
        manifest_path,
        page_number=1,
        bbox_relative=[0.1, 0.1, 0.9, 0.6],
        caption="Hình thủ công",
    )
    selected = update_candidate_status(
        manifest_path,
        manual.figure_id,
        status="selected",
        alt_text="Mô tả hình thử nghiệm",
    )
    manifest = load_figure_manifest(manifest_path)

    assert selected.status == "selected"
    assert selected.caption == "Hình thủ công"
    assert len(manifest.candidates) == 2


def test_export_selected_figure_to_docx(tmp_path):
    pdf_path = create_pdf_with_figure(tmp_path / "source.pdf")
    manifest, manifest_path = scan_pdf_figures(pdf_path, tmp_path / "workflow")
    candidate = manifest.candidates[0]

    update_candidate_status(
        manifest_path,
        candidate.figure_id,
        status="selected",
        caption="Hình 1. Quy trình huyết động",
    )
    snippet_path = export_figure_block_json(
        manifest_path,
        candidate.figure_id,
        tmp_path / "figure_block.json",
    )
    spec = build_selected_figure_review(
        manifest_path,
        title="Figure Workflow QA",
    )
    docx_path = tmp_path / "figure_qa.docx"
    created, warnings = render_review(
        spec=spec,
        output_path=docx_path,
        asset_base_dir=manifest_path.parent,
    )

    assert snippet_path.exists()
    assert created.exists()
    assert warnings == []

    with ZipFile(created) as archive:
        media = [name for name in archive.namelist() if name.startswith("word/media/")]
        assert media
