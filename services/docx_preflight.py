"""DOCX preflight, render, and reopen verification for v0.9."""

from __future__ import annotations

from pathlib import Path

from docx import Document

from renderer.docx_renderer import render_review
from schemas.review_schema import ReviewSpec
from schemas.studio_schema import (
    ClaimProvenanceRecord,
    PreflightIssue,
    PreflightReport,
    SectionApprovalRecord,
)
from services.claim_extractor import extract_review_claims
from services.quality_gate_v09 import advanced_quality_issues


def run_docx_preflight(
    review: ReviewSpec,
    *,
    review_version: int,
    asset_base_dir: str | Path,
    provenance: list[ClaimProvenanceRecord],
    approvals: list[SectionApprovalRecord],
    strict: bool = False,
) -> PreflightReport:
    base = Path(asset_base_dir).resolve()
    issues = list(advanced_quality_issues(review))

    if not review.title.strip():
        issues.append(
            PreflightIssue(
                code="PF-STRUCT-001",
                severity="error",
                category="structure",
                message="Review title is empty.",
                remediation="Add a document title.",
            )
        )

    if not review.sections:
        issues.append(
            PreflightIssue(
                code="PF-STRUCT-002",
                severity="error",
                category="structure",
                message="Review has no sections.",
                remediation="Add at least one section.",
            )
        )

    figure_count = 0
    for section in review.sections:
        for block in section.blocks:
            payload = block.model_dump()
            if payload.get("type") != "figure":
                continue
            figure_count += 1
            figure_path = Path(payload["path"])
            resolved = figure_path if figure_path.is_absolute() else base / figure_path
            if not resolved.exists():
                issues.append(
                    PreflightIssue(
                        code="PF-FIG-001",
                        severity="error",
                        category="figure",
                        section_title=section.title,
                        message=f"Required figure file does not exist: {resolved}",
                        remediation="Restore, recrop, or remove the figure block.",
                    )
                )
            if not str(payload.get("source_note") or "").strip():
                issues.append(
                    PreflightIssue(
                        code="PF-FIG-002",
                        severity="error" if strict else "warning",
                        category="figure",
                        section_title=section.title,
                        message="Figure has no source note.",
                        remediation="Add source document and page number.",
                    )
                )

    claims = extract_review_claims(review)
    high_risk = [claim for claim in claims if claim.high_risk]
    provenance_by_id = {item.claim_id: item for item in provenance}
    unverified_high_risk = 0

    for claim in high_risk:
        record = provenance_by_id.get(claim.claim_id)
        if record is None or record.status not in {"user_verified"}:
            unverified_high_risk += 1

    if unverified_high_risk:
        issues.append(
            PreflightIssue(
                code="PF-EVIDENCE-001",
                severity="error" if strict else "warning",
                category="human_review",
                message=(
                    f"{unverified_high_risk} high-risk claim(s) have not been "
                    "marked user_verified."
                ),
                remediation="Open claim provenance and verify each high-risk claim.",
            )
        )

    approval_by_index = {item.section_index: item for item in approvals}
    unapproved_sections = 0
    high_risk_titles = {claim.section_title for claim in high_risk}
    for index, section in enumerate(review.sections):
        if section.title not in high_risk_titles:
            continue
        record = approval_by_index.get(index)
        if record is None or record.status != "approved":
            unapproved_sections += 1

    if unapproved_sections:
        issues.append(
            PreflightIssue(
                code="PF-APPROVAL-001",
                severity="error" if strict else "warning",
                category="human_review",
                message=(
                    f"{unapproved_sections} high-risk section(s) are not approved."
                ),
                remediation="Have a qualified reviewer approve the section.",
            )
        )

    error_count = sum(item.severity == "error" for item in issues)
    warning_count = sum(item.severity == "warning" for item in issues)
    passed = error_count == 0 and (warning_count == 0 if strict else True)

    return PreflightReport(
        passed=passed,
        draft_only=not passed or warning_count > 0,
        review_version=review_version,
        issue_count=len(issues),
        error_count=error_count,
        warning_count=warning_count,
        checks={
            "sections": len(review.sections),
            "tables": sum(
                block.type == "table"
                for section in review.sections
                for block in section.blocks
            ),
            "figures": figure_count,
            "references": len(review.references),
            "claims": len(claims),
            "high_risk_claims": len(high_risk),
            "unverified_high_risk_claims": unverified_high_risk,
            "unapproved_high_risk_sections": unapproved_sections,
        },
        issues=issues,
    )


def render_and_verify_docx(
    review: ReviewSpec,
    *,
    output_path: str | Path,
    asset_base_dir: str | Path,
) -> tuple[Path, list[str], dict[str, int | bool]]:
    output = Path(output_path).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    created, warnings = render_review(
        spec=review,
        output_path=output,
        asset_base_dir=Path(asset_base_dir),
    )
    reopened = Document(created)
    verification = {
        "opened": True,
        "paragraphs": len(reopened.paragraphs),
        "tables": len(reopened.tables),
        "inline_shapes": len(reopened.inline_shapes),
        "sections": len(reopened.sections),
        "file_size_bytes": Path(created).stat().st_size,
    }
    return Path(created), list(warnings), verification
