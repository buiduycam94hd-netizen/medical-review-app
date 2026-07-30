"""Deterministic clinical quality gate for ReviewSpec outputs."""

from __future__ import annotations

import re
from pathlib import Path

from schemas.quality_gate_schema import (
    ClaimEvidence,
    QualityGateReport,
    QualityIssue,
    QualityMetrics,
)
from schemas.review_schema import ReviewSpec
from schemas.source_document_schema import PDFInspectionReport
from services.claim_extractor import extract_review_claims
from services.source_evidence_index import SourceEvidenceIndex


_METHODOLOGY_NOTE = (
    "This gate performs deterministic structure, privacy, numeric-consistency, "
    "and source-traceability checks. It does not prove clinical correctness "
    "and does not replace expert medical review."
)

_EMAIL_PATTERN = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    flags=re.IGNORECASE,
)
_PHONE_PATTERN = re.compile(
    r"(?<!\d)(?:\+?84|0)(?:[ .-]?\d){8,10}(?!\d)"
)
_IDENTIFIER_PATTERN = re.compile(
    r"\b(?:mrn|medical record|mã bệnh án|số bệnh án|cccd|cmnd)\b"
    r"\s*[:#-]?\s*[A-Z0-9-]{4,}",
    flags=re.IGNORECASE,
)


def load_review_spec(path: str | Path) -> ReviewSpec:
    review_path = Path(path)

    if not review_path.exists():
        raise FileNotFoundError(f"ReviewSpec not found: {review_path}")

    return ReviewSpec.model_validate_json(review_path.read_text(encoding="utf-8"))


def load_source_report(path: str | Path) -> PDFInspectionReport:
    report_path = Path(path)

    if not report_path.exists():
        raise FileNotFoundError(
            f"PDF inspection report not found: {report_path}"
        )

    return PDFInspectionReport.model_validate_json(
        report_path.read_text(encoding="utf-8")
    )


def _review_text(review: ReviewSpec) -> str:
    return review.model_dump_json()


def _add_privacy_issues(review: ReviewSpec, issues: list[QualityIssue]) -> None:
    text = _review_text(review)

    checks = (
        (_EMAIL_PATTERN, "QG-PRIV-001", "Possible email address found in review output."),
        (_PHONE_PATTERN, "QG-PRIV-002", "Possible phone number found in review output."),
        (
            _IDENTIFIER_PATTERN,
            "QG-PRIV-003",
            "Possible patient or record identifier found in review output.",
        ),
    )

    for pattern, code, message in checks:
        if pattern.search(text):
            issues.append(
                QualityIssue(
                    code=code,
                    severity="error",
                    category="privacy",
                    message=message,
                    remediation=(
                        "Remove or de-identify the value before saving, "
                        "sharing, or sending content to an external model."
                    ),
                )
            )


def _add_structure_issues(
    review: ReviewSpec,
    asset_base_dir: str | Path | None,
    issues: list[QualityIssue],
) -> None:
    if not review.sections:
        issues.append(
            QualityIssue(
                code="QG-STRUCT-001",
                severity="error",
                category="structure",
                message="Review contains no sections.",
                remediation="Add at least one clinically meaningful section.",
            )
        )

    references = [
        str(reference).strip()
        for reference in review.references
        if str(reference).strip()
    ]

    if not references:
        issues.append(
            QualityIssue(
                code="QG-REF-001",
                severity="warning",
                category="reference_quality",
                message="Review contains no references.",
                remediation=(
                    "Add source references or document provenance before "
                    "clinical use."
                ),
            )
        )

    normalized_references = [item.casefold() for item in references]

    if len(normalized_references) != len(set(normalized_references)):
        issues.append(
            QualityIssue(
                code="QG-REF-002",
                severity="warning",
                category="reference_quality",
                message="Duplicate references were detected.",
                remediation="Remove duplicate reference entries.",
            )
        )

    base_dir = Path(asset_base_dir) if asset_base_dir is not None else None

    for section in review.sections:
        for block in section.blocks:
            payload = block.model_dump()

            if payload.get("type") != "figure":
                continue

            source_note = str(payload.get("source_note") or "").strip()
            figure_path = str(payload.get("path") or "").strip()
            required = bool(payload.get("required", False))

            if not source_note:
                issues.append(
                    QualityIssue(
                        code="QG-FIG-001",
                        severity="warning",
                        category="figure_quality",
                        message=(
                            f"Figure in section '{section.title}' has no "
                            "source note."
                        ),
                        section_title=section.title,
                        remediation="Add the source document and page number.",
                    )
                )

            if required and base_dir is not None and figure_path:
                resolved = (
                    Path(figure_path)
                    if Path(figure_path).is_absolute()
                    else base_dir / figure_path
                )

                if not resolved.exists():
                    issues.append(
                        QualityIssue(
                            code="QG-FIG-002",
                            severity="error",
                            category="figure_quality",
                            message=f"Required figure asset does not exist: {resolved}",
                            section_title=section.title,
                            remediation=(
                                "Restore the selected figure file or remove "
                                "the required figure block."
                            ),
                        )
                    )


def run_quality_gate(
    review: ReviewSpec,
    source_report: PDFInspectionReport,
    *,
    asset_base_dir: str | Path | None = None,
    minimum_source_score: float = 0.16,
    minimum_coverage_ratio: float = 0.70,
    fail_on_warning: bool = False,
) -> QualityGateReport:
    if not 0 <= minimum_source_score <= 1:
        raise ValueError("minimum_source_score must be between 0 and 1.")

    if not 0 <= minimum_coverage_ratio <= 1:
        raise ValueError("minimum_coverage_ratio must be between 0 and 1.")

    claims = extract_review_claims(review)
    evidence_index = SourceEvidenceIndex(source_report)
    evidence: list[ClaimEvidence] = []
    issues: list[QualityIssue] = []

    _add_structure_issues(review, asset_base_dir, issues)
    _add_privacy_issues(review, issues)

    if not evidence_index.pages:
        issues.append(
            QualityIssue(
                code="QG-SRC-001",
                severity="error",
                category="source_traceability",
                message="Source report contains no extractable page text.",
                remediation=(
                    "Use a text PDF or complete OCR before synthesis and "
                    "quality review."
                ),
            )
        )

    traceable_claims = 0
    numeric_claims = 0
    fully_supported_numeric_claims = 0

    for claim in claims:
        claim_evidence = evidence_index.find_evidence(
            claim,
            minimum_score=minimum_source_score,
        )
        evidence.append(claim_evidence)

        if claim_evidence.best_score >= minimum_source_score:
            traceable_claims += 1

        if claim.numeric_tokens:
            numeric_claims += 1

            if not claim_evidence.unmatched_numeric_tokens:
                fully_supported_numeric_claims += 1
            else:
                issues.append(
                    QualityIssue(
                        code="QG-NUM-001",
                        severity="error" if claim.high_risk else "warning",
                        category=(
                            "medication_safety"
                            if any(
                                unit in claim.text.lower()
                                for unit in (
                                    "mg", "mcg", "µg", "ug", "ml",
                                    "mmol/l", "mg/dl",
                                )
                            )
                            else "numeric_consistency"
                        ),
                        message=(
                            "Numeric values were not found on the most "
                            "relevant source pages: "
                            + ", ".join(claim_evidence.unmatched_numeric_tokens)
                        ),
                        claim_id=claim.claim_id,
                        section_title=claim.section_title,
                        page_numbers=claim_evidence.supporting_pages,
                        remediation=(
                            "Verify the value, unit, decimal separator, and "
                            "source page before clinical use."
                        ),
                    )
                )

        if claim.high_risk and claim_evidence.best_score < minimum_source_score:
            issues.append(
                QualityIssue(
                    code="QG-SRC-002",
                    severity="warning",
                    category="source_traceability",
                    message=(
                        "High-risk claim has weak lexical support in the "
                        "source document."
                    ),
                    claim_id=claim.claim_id,
                    section_title=claim.section_title,
                    page_numbers=claim_evidence.supporting_pages,
                    remediation=(
                        "Link the claim to a specific source page or rewrite "
                        "it using source-supported wording."
                    ),
                )
            )

    total_claims = len(claims)
    source_coverage_ratio = (
        traceable_claims / total_claims if total_claims else 1.0
    )
    numeric_support_ratio = (
        fully_supported_numeric_claims / numeric_claims
        if numeric_claims
        else 1.0
    )

    if total_claims and source_coverage_ratio < minimum_coverage_ratio:
        issues.append(
            QualityIssue(
                code="QG-SRC-003",
                severity="warning",
                category="source_traceability",
                message=(
                    "Overall source coverage is below the configured "
                    f"threshold: {source_coverage_ratio:.1%} < "
                    f"{minimum_coverage_ratio:.1%}."
                ),
                remediation=(
                    "Review weakly supported sections and add page-level "
                    "traceability."
                ),
            )
        )

    error_count = sum(issue.severity == "error" for issue in issues)
    warning_count = sum(issue.severity == "warning" for issue in issues)
    info_count = sum(issue.severity == "info" for issue in issues)
    passed = error_count == 0 and (
        warning_count == 0 if fail_on_warning else True
    )

    metrics = QualityMetrics(
        total_claims=total_claims,
        high_risk_claims=sum(claim.high_risk for claim in claims),
        traceable_claims=traceable_claims,
        numeric_claims=numeric_claims,
        fully_supported_numeric_claims=fully_supported_numeric_claims,
        source_coverage_ratio=source_coverage_ratio,
        numeric_support_ratio=numeric_support_ratio,
        error_count=error_count,
        warning_count=warning_count,
        info_count=info_count,
    )

    return QualityGateReport(
        passed=passed,
        review_title=review.title,
        source_file=source_report.metadata.file_name,
        methodology_note=_METHODOLOGY_NOTE,
        metrics=metrics,
        claims=claims,
        evidence=evidence,
        issues=issues,
    )
