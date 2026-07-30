"""Heuristic source-page index for review traceability checks."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from schemas.quality_gate_schema import ClaimEvidence, ReviewClaim
from schemas.source_document_schema import PDFInspectionReport


_TOKEN_PATTERN = re.compile(r"[a-zA-ZÀ-ỹ0-9µ%/.,-]+", flags=re.UNICODE)

_STOPWORDS = {
    "và", "của", "là", "có", "trong", "được", "cho", "với", "một",
    "các", "những", "theo", "khi", "tại", "từ", "đến", "the", "and",
    "of", "to", "in", "for", "with", "a", "an", "is", "are",
}


def normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).lower()
    normalized = normalized.replace(",", ".")
    return " ".join(normalized.split())


def tokenize(text: str) -> set[str]:
    tokens = {
        token.strip(".,;:()[]{}").lower()
        for token in _TOKEN_PATTERN.findall(normalize_text(text))
    }
    return {
        token
        for token in tokens
        if len(token) >= 2 and token not in _STOPWORDS
    }


def normalize_numeric_token(value: str) -> str:
    return normalize_text(value).replace(" ", "")


@dataclass(frozen=True, slots=True)
class IndexedPage:
    page_number: int
    normalized_text: str
    tokens: set[str]


class SourceEvidenceIndex:
    def __init__(self, report: PDFInspectionReport) -> None:
        self.source_file = report.metadata.file_name
        self.pages = [
            IndexedPage(
                page_number=page.page_number,
                normalized_text=normalize_text(page.text),
                tokens=tokenize(page.text),
            )
            for page in report.pages
            if page.text.strip()
        ]

    def find_evidence(
        self,
        claim: ReviewClaim,
        minimum_score: float = 0.16,
        maximum_pages: int = 5,
    ) -> ClaimEvidence:
        claim_normalized = normalize_text(claim.text)
        claim_tokens = tokenize(claim.text)
        normalized_numbers = {
            normalize_numeric_token(token): token
            for token in claim.numeric_tokens
        }

        scored = []

        for page in self.pages:
            if claim_normalized and claim_normalized in page.normalized_text:
                lexical_score = 1.0
            elif claim_tokens:
                overlap = len(claim_tokens & page.tokens)
                lexical_score = overlap / max(1, min(len(claim_tokens), 20))
            else:
                lexical_score = 0.0

            matched_numbers = {
                original
                for normalized, original in normalized_numbers.items()
                if normalized and normalized in page.normalized_text.replace(" ", "")
            }
            numeric_score = (
                len(matched_numbers) / len(normalized_numbers)
                if normalized_numbers
                else 1.0
            )
            score = min(1.0, 0.78 * lexical_score + 0.22 * numeric_score)
            scored.append((score, page.page_number, matched_numbers))

        scored.sort(key=lambda item: (-item[0], item[1]))
        qualifying = [
            item for item in scored if item[0] >= minimum_score
        ][:maximum_pages]

        matched = {
            token
            for _, _, page_matches in qualifying
            for token in page_matches
        }
        unmatched = [
            token
            for token in claim.numeric_tokens
            if token not in matched
        ]

        return ClaimEvidence(
            claim_id=claim.claim_id,
            best_score=scored[0][0] if scored else 0.0,
            supporting_pages=[page for _, page, _ in qualifying],
            matched_numeric_tokens=[
                token for token in claim.numeric_tokens if token in matched
            ],
            unmatched_numeric_tokens=unmatched,
        )
