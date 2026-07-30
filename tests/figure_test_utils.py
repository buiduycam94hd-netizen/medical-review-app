"""Test helpers for the Figure Workflow."""

from __future__ import annotations

from pathlib import Path

import fitz


def create_pdf_with_figure(path: str | Path) -> Path:
    output = Path(path)
    pixmap = fitz.Pixmap(
        fitz.csRGB,
        fitz.IRect(0, 0, 240, 140),
        False,
    )
    pixmap.clear_with(205)
    image_bytes = pixmap.tobytes("png")

    document = fitz.open()
    page = document.new_page(width=595, height=842)
    page.insert_text((72, 72), "Sample medical figure test")
    page.insert_image(
        fitz.Rect(80, 130, 515, 385),
        stream=image_bytes,
    )
    page.insert_text(
        (80, 415),
        "Figure 1. Hemodynamic workflow for testing.",
    )
    document.save(output)
    document.close()
    return output
