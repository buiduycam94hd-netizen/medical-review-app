"""Tests for the local Streamlit orchestration service."""

from __future__ import annotations

from pathlib import Path

import fitz

from core.ai_settings import AISettings
from schemas.synthesis_request_schema import SynthesisRequest
from services.local_pipeline import (
    create_local_run,
    run_docx_stage,
    run_pdf_stage,
    run_quality_stage,
    run_synthesis_stage,
)


def create_pdf_bytes() -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        (
            "Norepinephrine may be initiated at 0.05 mcg/kg/min "
            "with close monitoring in cardiogenic shock."
        ),
    )
    content = document.tobytes()
    document.close()
    return content


def test_create_local_run_and_pdf_stage(tmp_path):
    paths = create_local_run(
        tmp_path,
        "source.pdf",
        create_pdf_bytes(),
    )
    report = run_pdf_stage(paths, max_thumbnail_pages=1)

    assert paths.source_pdf.exists()
    assert paths.intake_json.exists()
    assert report.metadata.page_count == 1
    assert len(list(paths.thumbnails_dir.glob("*.png"))) == 1


def test_mock_pipeline_creates_review_quality_and_docx(tmp_path):
    paths = create_local_run(
        tmp_path,
        "source.pdf",
        create_pdf_bytes(),
    )
    source_report = run_pdf_stage(paths)
    settings = AISettings(
        api_key=None,
        model="mock",
        mock_ai=True,
        temperature=0.1,
        max_chunk_chars=2000,
        max_chunks=3,
    )
    request = SynthesisRequest(
        topic="Cardiogenic shock",
        audience="Physicians",
        language="en",
        detail_level="standard",
        max_chunk_chars=2000,
        max_chunks=3,
    )

    synthesis = run_synthesis_stage(
        paths,
        source_report,
        request,
        settings,
        use_mock=True,
    )
    quality = run_quality_stage(
        paths,
        synthesis.review_spec,
        source_report,
    )
    created_path, warnings = run_docx_stage(
        paths,
        synthesis.review_spec,
    )

    assert paths.review_json.exists()
    assert paths.quality_json.exists()
    assert Path(created_path).exists()
    assert quality.metrics.total_claims >= 1
    assert isinstance(warnings, list)
