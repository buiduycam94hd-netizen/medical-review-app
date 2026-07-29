"""Tests for PDF intake and text extraction."""

from __future__ import annotations

import fitz
import pytest

from services.pdf_parser import inspect_pdf


def create_text_pdf(path):
    document = fitz.open()

    first = document.new_page()
    first.insert_text(
        (72, 72),
        "Medical Review App PDF Intake test page with extractable text.",
    )

    second = document.new_page()
    second.insert_text(
        (72, 72),
        "Second page for validating page order and character counts.",
    )

    document.set_metadata(
        {
            "title": "PDF Intake Test",
            "author": "Medical Review App",
        }
    )
    document.save(path)
    document.close()


def create_empty_pdf(path):
    document = fitz.open()
    document.new_page()
    document.save(path)
    document.close()


def test_inspect_text_pdf(tmp_path):
    pdf_path = tmp_path / "text_source.pdf"
    thumbnail_dir = tmp_path / "thumbnails"
    create_text_pdf(pdf_path)

    report = inspect_pdf(
        pdf_path,
        render_thumbnails=True,
        thumbnail_dir=thumbnail_dir,
        max_thumbnail_pages=1,
    )

    assert report.metadata.page_count == 2
    assert report.metadata.title == "PDF Intake Test"
    assert report.metadata.author == "Medical Review App"
    assert report.document_kind == "text"
    assert report.text_page_count == 2
    assert report.scanned_page_count == 0
    assert report.total_text_character_count > 0
    assert report.pages[0].page_number == 1
    assert report.pages[0].thumbnail_path is not None
    assert report.pages[1].thumbnail_path is None
    assert len(report.warnings) == 1


def test_inspect_empty_pdf(tmp_path):
    pdf_path = tmp_path / "empty_source.pdf"
    create_empty_pdf(pdf_path)

    report = inspect_pdf(pdf_path)

    assert report.metadata.page_count == 1
    assert report.document_kind == "empty"
    assert report.empty_page_count == 1


def test_inspect_missing_pdf(tmp_path):
    with pytest.raises(FileNotFoundError):
        inspect_pdf(tmp_path / "missing.pdf")


def test_reject_non_pdf(tmp_path):
    text_path = tmp_path / "not_pdf.txt"
    text_path.write_text("Not a PDF", encoding="utf-8")

    with pytest.raises(ValueError):
        inspect_pdf(text_path)
