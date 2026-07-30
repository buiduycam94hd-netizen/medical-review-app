"""Additional deterministic checks for statistical and medication wording."""

from __future__ import annotations

import re

from schemas.review_schema import ReviewSpec
from schemas.studio_schema import PreflightIssue


_PLACEHOLDER_PATTERNS = (
    re.compile(r"\b(?:TODO|TBD|FIXME|PLACEHOLDER)\b", re.IGNORECASE),
    re.compile(r"\{\{[^{}]+\}\}"),
    re.compile(r"\[\[CIT(?:ATION)?:[^\]]+\]\]", re.IGNORECASE),
    re.compile(r"\[SOURCE:[^\]]+\]", re.IGNORECASE),
)

_ABSOLUTE_LANGUAGE = (
    "luôn luôn",
    "chắc chắn",
    "tuyệt đối",
    "hoàn toàn loại bỏ",
    "always",
    "guaranteed",
    "eliminates all",
)

_EQUIVALENCE_LANGUAGE = (
    "tương đương",
    "equivalent",
    "không thua kém",
    "non-inferior",
    "noninferior",
)

_NO_DIFFERENCE_LANGUAGE = (
    "không khác biệt có ý nghĩa",
    "không có khác biệt có ý nghĩa",
    "no significant difference",
    "not statistically significant",
)

_DOSE_PATTERN = re.compile(
    r"(?P<value>\d+(?:[.,]\d+)?)\s*"
    r"(?P<unit>mg|mcg|µg|ug|g|ml|mL|mmol/L|mg/dL)\b",
    re.IGNORECASE,
)

_REVERSED_RANGE_PATTERN = re.compile(
    r"(?P<first>\d+(?:[.,]\d+)?)\s*[-–]\s*"
    r"(?P<second>\d+(?:[.,]\d+)?)\s*"
    r"(?:mg|mcg|µg|ug|g|ml|mL|mmol/L|mg/dL)\b",
    re.IGNORECASE,
)


def review_plain_text(review: ReviewSpec) -> str:
    chunks: list[str] = [review.title, review.subtitle or ""]
    for section in review.sections:
        chunks.append(section.title)
        for block in section.blocks:
            payload = block.model_dump()
            chunks.extend(
                str(value)
                for value in payload.values()
                if isinstance(value, (str, int, float))
            )
            if payload.get("type") == "table":
                chunks.extend(str(item) for item in payload.get("headers", []))
                for row in payload.get("rows", []):
                    chunks.extend(str(item) for item in row)
    chunks.extend(review.references)
    return "\n".join(item for item in chunks if item)


def advanced_quality_issues(review: ReviewSpec) -> list[PreflightIssue]:
    """Return deterministic warnings not covered by the v0.5 gate."""
    issues: list[PreflightIssue] = []
    text = review_plain_text(review)
    lowered = text.casefold()

    for pattern in _PLACEHOLDER_PATTERNS:
        if pattern.search(text):
            issues.append(
                PreflightIssue(
                    code="PF-PLACEHOLDER-001",
                    severity="error",
                    category="placeholder",
                    message="Unresolved placeholder or internal citation token was found.",
                    remediation="Replace the token with final text or a real reference.",
                )
            )
            break

    for phrase in _ABSOLUTE_LANGUAGE:
        if phrase in lowered:
            issues.append(
                PreflightIssue(
                    code="QG-LANG-001",
                    severity="warning",
                    category="overclaim",
                    message=f"Potentially absolute clinical wording detected: '{phrase}'.",
                    remediation=(
                        "Use calibrated wording and verify that the cited evidence "
                        "supports an absolute statement."
                    ),
                )
            )

    has_equivalence = any(phrase in lowered for phrase in _EQUIVALENCE_LANGUAGE)
    has_no_difference = any(phrase in lowered for phrase in _NO_DIFFERENCE_LANGUAGE)
    if has_equivalence and has_no_difference:
        issues.append(
            PreflightIssue(
                code="QG-STAT-001",
                severity="error",
                category="statistical_interpretation",
                message=(
                    "The review contains both 'no significant difference' and "
                    "equivalence/non-inferiority wording. Lack of significance "
                    "does not by itself establish equivalence."
                ),
                remediation=(
                    "Verify the original study design, equivalence margin, and "
                    "confidence interval before using equivalence language."
                ),
            )
        )

    for match in _REVERSED_RANGE_PATTERN.finditer(text):
        first = float(match.group("first").replace(",", "."))
        second = float(match.group("second").replace(",", "."))
        if first > second:
            issues.append(
                PreflightIssue(
                    code="QG-DOSE-001",
                    severity="error",
                    category="medication_safety",
                    message=f"Possible reversed medication range: {match.group(0)}.",
                    remediation="Verify the lower and upper bounds against the source.",
                )
            )

    units = {match.group("unit").casefold() for match in _DOSE_PATTERN.finditer(text)}
    if {"mg", "mcg"} <= units or {"mg", "µg"} <= units or {"mg", "ug"} <= units:
        issues.append(
            PreflightIssue(
                code="QG-DOSE-002",
                severity="warning",
                category="medication_safety",
                message=(
                    "Both mg and microgram units occur in the review. This may be "
                    "correct, but requires an explicit human unit check."
                ),
                remediation="Verify each drug, dose, route, and rate against its source.",
            )
        )

    normalized_refs = [item.strip().casefold() for item in review.references if item.strip()]
    if len(normalized_refs) != len(set(normalized_refs)):
        issues.append(
            PreflightIssue(
                code="PF-REF-001",
                severity="warning",
                category="references",
                message="Duplicate references were detected.",
                remediation="Normalize and deduplicate the reference list.",
            )
        )

    return issues
