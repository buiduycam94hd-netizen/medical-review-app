from schemas.review_schema import ReviewSpec
from schemas.source_document_schema import (
    PDFInspectionReport,
    PDFPageReport,
    SourceDocumentMetadata,
)
from services.clinical_quality_gate import run_quality_gate


def build_source(text: str) -> PDFInspectionReport:
    return PDFInspectionReport(
        metadata=SourceDocumentMetadata(
            source_path="source.pdf",
            file_name="source.pdf",
            file_size_bytes=100,
            sha256="d" * 64,
            page_count=1,
            inspected_at_utc=SourceDocumentMetadata.inspected_now(),
        ),
        document_kind="text",
        text_page_count=1,
        scanned_page_count=0,
        mixed_page_count=0,
        empty_page_count=0,
        total_text_character_count=len(text),
        pages=[
            PDFPageReport(
                page_number=1,
                width_points=595,
                height_points=842,
                rotation=0,
                text=text,
                text_character_count=len(text),
                image_count=0,
                kind="text",
            )
        ],
    )


def build_review(text: str) -> ReviewSpec:
    return ReviewSpec.model_validate(
        {
            "title": "Clinical review",
            "short_title": "Clinical",
            "sections": [
                {
                    "title": "Treatment",
                    "level": 2,
                    "blocks": [{"type": "paragraph", "text": text}],
                }
            ],
            "references": ["Source guideline"],
        }
    )


def test_quality_gate_passes_supported_numeric_claim():
    text = (
        "Norepinephrine may be initiated at "
        "0.05 mcg/kg/min with close monitoring."
    )
    report = run_quality_gate(build_review(text), build_source(text))

    assert report.passed is True
    assert report.metrics.error_count == 0
    assert report.metrics.numeric_support_ratio == 1.0


def test_quality_gate_flags_unsupported_numeric_claim():
    review = build_review(
        "Norepinephrine should be given at 99 mg every hour."
    )
    source = build_source(
        "Norepinephrine may be initiated at 0.05 mcg/kg/min."
    )
    report = run_quality_gate(review, source)

    assert report.passed is False
    assert any(issue.code == "QG-NUM-001" for issue in report.issues)


def test_quality_gate_flags_possible_phi():
    review = build_review(
        "Liên hệ bệnh nhân theo số điện thoại 0912345678 để tái khám."
    )
    source = build_source(
        "Follow-up should be arranged after hospital discharge."
    )
    report = run_quality_gate(review, source)

    assert report.passed is False
    assert any(issue.category == "privacy" for issue in report.issues)
