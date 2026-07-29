from pathlib import Path

import pytest
from docx import Document
from pydantic import ValidationError

from renderer.docx_renderer import render_review
from schemas.review_schema import ReviewSpec


def build_valid_spec() -> ReviewSpec:
    return ReviewSpec.model_validate(
        {
            "title": "Test Review",
            "sections": [
                {
                    "title": "Section One",
                    "level": 1,
                    "blocks": [
                        {
                            "type": "paragraph",
                            "text": "A test paragraph."
                        },
                        {
                            "type": "table",
                            "headers": ["A", "B"],
                            "rows": [["1", "2"]]
                        }
                    ]
                }
            ]
        }
    )


def test_render_review_creates_valid_docx(tmp_path: Path) -> None:
    output_path = tmp_path / "test_review.docx"
    path, warnings = render_review(
        spec=build_valid_spec(),
        output_path=output_path,
        asset_base_dir=tmp_path,
    )

    assert path.exists()
    assert path.stat().st_size > 0
    assert warnings == []

    reopened = Document(path)
    text = "\n".join(paragraph.text for paragraph in reopened.paragraphs)
    assert "Test Review" in text
    assert "Section One" in text


def test_table_width_validation() -> None:
    with pytest.raises(ValidationError):
        ReviewSpec.model_validate(
            {
                "title": "Invalid Review",
                "sections": [
                    {
                        "title": "Section",
                        "blocks": [
                            {
                                "type": "table",
                                "headers": ["A", "B"],
                                "rows": [["only one cell"]]
                            }
                        ]
                    }
                ]
            }
        )
