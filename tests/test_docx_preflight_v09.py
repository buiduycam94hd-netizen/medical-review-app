from schemas.review_schema import ParagraphBlock, ReviewSpec, SectionSpec
from services.docx_preflight import run_docx_preflight


def review_with_text(text: str) -> ReviewSpec:
    return ReviewSpec(
        title="Review",
        sections=[
            SectionSpec(
                title="Evidence",
                blocks=[ParagraphBlock(type="paragraph", text=text)],
            )
        ],
        references=["Source"],
    )


def test_preflight_detects_equivalence_overclaim_and_placeholder(tmp_path):
    review = review_with_text(
        "Không khác biệt có ý nghĩa, do đó hai phương pháp tương đương. TODO"
    )
    report = run_docx_preflight(
        review,
        review_version=1,
        asset_base_dir=tmp_path,
        provenance=[],
        approvals=[],
    )

    codes = {issue.code for issue in report.issues}
    assert report.passed is False
    assert "QG-STAT-001" in codes
    assert "PF-PLACEHOLDER-001" in codes


def test_preflight_allows_clean_non_risk_review(tmp_path):
    report = run_docx_preflight(
        review_with_text("This is a descriptive overview without dose claims."),
        review_version=1,
        asset_base_dir=tmp_path,
        provenance=[],
        approvals=[],
    )

    assert report.error_count == 0
    assert report.passed is True
