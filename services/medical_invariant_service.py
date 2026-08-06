"""Conservative invariants used when repairing generated medical language."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass


_NUMBER_PATTERN = re.compile(
    r"(?<![\w])(?:[<>≤≥~≈]?\s*)?"
    r"(?:\d{1,3}(?:[.,]\d+)?(?:\s*[–—-]\s*\d{1,3}(?:[.,]\d+)?)?"
    r"|\.\d+)"
    r"(?:\s*(?:%|‰|mg|g|kg|µg|ug|mcg|mL|ml|L|l|mmol|mol|"
    r"mm\s*Hg|cm|m²|m2|/min|/phút|/h|giờ|ngày|năm))?",
    flags=re.IGNORECASE,
)
_CITATION_PATTERN = re.compile(
    r"(?:\b(?:doi|pmid)\s*[:=]?\s*[A-Za-z0-9./_-]+|"
    r"\bev_[a-f0-9]{8,80}\b|\[[0-9,;\s–—-]+\])",
    flags=re.IGNORECASE,
)
_ACRONYM_PATTERN = re.compile(r"\b[A-Z][A-Z0-9-]{1,20}\b")
_TRIAL_PATTERN = re.compile(
    r"\b(?:STARRT-AKI|AKIKI|IDEAL-ICU|ELAIN|ECLS-SHOCK|"
    r"CULPRIT-SHOCK|IABP-SHOCK\s*II|DanGer\s+Shock|SHOCK)\b",
    flags=re.IGNORECASE,
)
_MEDICAL_LATIN_PATTERN = re.compile(
    r"\b(?:norepinephrine|epinephrine|dopamine|dobutamine|milrinone|"
    r"levosimendan|vasopressin|ECMO|VA-ECMO|IABP|CRRT|RRT|KDIGO|"
    r"SCAI|HFSA|PCI|STEMI|NGAL|SOFA|SAPS\s*II)\b",
    flags=re.IGNORECASE,
)


def _normalized(value: str) -> str:
    return unicodedata.normalize("NFC", value).strip()


def _counter(pattern: re.Pattern[str], text: str) -> Counter[str]:
    return Counter(_normalized(item).casefold() for item in pattern.findall(text))


@dataclass(frozen=True, slots=True)
class MedicalInvariantFingerprint:
    """Stable multiset fingerprint for clinical values and traceability IDs."""

    numbers: Counter[str]
    citations: Counter[str]
    acronyms: Counter[str]
    trials: Counter[str]
    medical_entities: Counter[str]

    def as_payload(self) -> dict[str, dict[str, int]]:
        return {
            "numbers": dict(sorted(self.numbers.items())),
            "citations": dict(sorted(self.citations.items())),
            "acronyms": dict(sorted(self.acronyms.items())),
            "trials": dict(sorted(self.trials.items())),
            "medical_entities": dict(sorted(self.medical_entities.items())),
        }

    @property
    def digest(self) -> str:
        raw = json.dumps(
            self.as_payload(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()


def build_medical_invariant_fingerprint(text: str) -> MedicalInvariantFingerprint:
    """Extract invariants that a language-only repair must preserve exactly."""
    normalized = _normalized(text)
    return MedicalInvariantFingerprint(
        numbers=_counter(_NUMBER_PATTERN, normalized),
        citations=_counter(_CITATION_PATTERN, normalized),
        acronyms=_counter(_ACRONYM_PATTERN, normalized),
        trials=_counter(_TRIAL_PATTERN, normalized),
        medical_entities=_counter(_MEDICAL_LATIN_PATTERN, normalized),
    )


def medical_invariants_preserved(before: str, after: str) -> bool:
    """Return whether repair output preserves all protected token multisets."""
    return (
        build_medical_invariant_fingerprint(before).as_payload()
        == build_medical_invariant_fingerprint(after).as_payload()
    )
