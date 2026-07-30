from schemas.quality_gate_schema import ReviewClaim
from schemas.source_document_schema import (
    PDFInspectionReport,
    PDFPageReport,
    SourceDocumentMetadata,
)
from services.source_evidence_index import SourceEvidenceIndex


def build_report() -> PDFInspectionReport:
    return PDFInspectionReport(
        metadata=SourceDocumentMetadata(
            source_path="source.pdf",
            file_name="source.pdf",
            file_size_bytes=100,
            sha256="c" * 64,
            page_count=2,
            inspected_at_utc=SourceDocumentMetadata.inspected_now(),
        ),
        document_kind="text",
        text_page_count=2,
        scanned_page_count=0,
        mixed_page_count=0,
        empty_page_count=0,
        total_text_character_count=120,
        pages=[
            PDFPageReport(
                page_number=1,
                width_points=595,
                height_points=842,
                rotation=0,
                text=(
                    "Norepinephrine was administered at "
                    "0.05 mcg/kg/min for shock."
                ),
                text_character_count=58,
                image_count=0,
                kind="text",
            ),
            PDFPageReport(
                page_number=2,
                width_points=595,
                height_points=842,
                rotation=0,
                text="Follow-up and general monitoring information.",
                text_character_count=42,
                image_count=0,
                kind="text",
            ),
        ],
    )


def test_find_evidence_matches_page_and_number():
    claim = ReviewClaim(
        claim_id="claim_0001",
        section_title="Treatment",
        location="section[1]",
        text=(
            "Norepinephrine was administered at "
            "0.05 mcg/kg/min for shock."
        ),
        numeric_tokens=["0.05 mcg/kg/min"],
        high_risk=True,
    )
    evidence = SourceEvidenceIndex(build_report()).find_evidence(claim)

    assert evidence.supporting_pages[0] == 1
    assert evidence.unmatched_numeric_tokens == []
    assert evidence.best_score > 0.8
