"""Extract checkable statements from ReviewSpec blocks."""

from __future__ import annotations

import re
from typing import Any

from schemas.quality_gate_schema import ReviewClaim
from schemas.review_schema import ReviewSpec


_NUMBER_PATTERN = re.compile(
    r"(?<!\w)"
    r"\d+(?:[.,]\d+)?"
    r"(?:\s*(?:%|mg|g|mcg|µg|ug|ml|mL|l|L|"
    r"mmHg|cmH2O|mmol/L|mg/dL|mEq/L|bpm|lần/phút|"
    r"giờ|phút|ngày|tuần|tháng|năm))?"
    r"(?!\w)",
    flags=re.IGNORECASE,
)

_HIGH_RISK_TERMS = {
    "liều",
    "dose",
    "mg",
    "mcg",
    "µg",
    "ug",
    "mmol/l",
    "mg/dl",
    "chống chỉ định",
    "contraindication",
    "không được",
    "bắt buộc",
    "khuyến cáo",
    "recommend",
    "tử vong",
    "mortality",
    "nguy cơ",
    "risk",
    "đích",
    "target",
    "ngưỡng",
    "threshold",
}


def extract_numeric_tokens(text: str) -> list[str]:
    found = []

    for match in _NUMBER_PATTERN.finditer(text):
        token = " ".join(match.group(0).strip().lower().split())

        if token not in found:
            found.append(token)

    return found


def is_high_risk_claim(text: str, numeric_tokens: list[str]) -> bool:
    lowered = text.lower()
    return bool(numeric_tokens) or any(term in lowered for term in _HIGH_RISK_TERMS)


def _combine_text(*values: Any) -> str:
    parts = [str(value).strip() for value in values if value is not None]
    return " ".join(part for part in parts if part).strip()


def extract_review_claims(review: ReviewSpec) -> list[ReviewClaim]:
    claims = []

    def append_claim(section_title: str, location: str, text: str) -> None:
        cleaned = " ".join(text.split())

        if len(cleaned) < 12:
            return

        numeric_tokens = extract_numeric_tokens(cleaned)
        claims.append(
            ReviewClaim(
                claim_id=f"claim_{len(claims) + 1:04d}",
                section_title=section_title,
                location=location,
                text=cleaned,
                numeric_tokens=numeric_tokens,
                high_risk=is_high_risk_claim(cleaned, numeric_tokens),
            )
        )

    for section_index, section in enumerate(review.sections, start=1):
        section_title = section.title

        for block_index, block in enumerate(section.blocks, start=1):
            payload = block.model_dump()
            block_type = str(payload.get("type", "unknown"))
            location = (
                f"section[{section_index}].block[{block_index}]"
                f"({block_type})"
            )

            if block_type == "paragraph":
                append_claim(section_title, location, _combine_text(payload.get("text")))
            elif block_type == "bullet":
                append_claim(
                    section_title,
                    location,
                    _combine_text(payload.get("bold_text"), payload.get("text")),
                )
            elif block_type == "numbered_step":
                append_claim(
                    section_title,
                    location,
                    _combine_text(payload.get("title"), payload.get("text")),
                )
            elif block_type == "info_box":
                append_claim(
                    section_title,
                    location,
                    _combine_text(payload.get("title"), payload.get("text")),
                )
            elif block_type == "table":
                headers = payload.get("headers") or []
                rows = payload.get("rows") or []

                for row_index, row in enumerate(rows, start=1):
                    row_text = _combine_text(
                        " | ".join(str(item) for item in headers),
                        " | ".join(str(item) for item in row),
                    )
                    append_claim(
                        section_title,
                        f"{location}.row[{row_index}]",
                        row_text,
                    )

    return claims
