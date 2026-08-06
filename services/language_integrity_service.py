"""Deterministic Vietnamese language integrity validation for generated content."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Callable, Iterable

from core.language_policy import LANGUAGE_POLICY_VERSION, is_vietnamese_language
from schemas.chapter_synthesis_schema import ChapterDraft, ChapterPlan
from schemas.language_integrity_schema import (
    LanguageIntegrityReport,
    LanguageIssue,
)
from schemas.review_schema import ReviewSpec


_VIETNAMESE_DIACRITICS = frozenset(
    "ăâđêôơư"
    "áàảãạấầẩẫậắằẳẵặ"
    "éèẻẽẹếềểễệ"
    "íìỉĩị"
    "óòỏõọốồổỗộớờởỡợ"
    "úùủũụứừửữự"
    "ýỳỷỹỵ"
    "ĂÂĐÊÔƠƯ"
    "ÁÀẢÃẠẤẦẨẪẬẮẰẲẴẶ"
    "ÉÈẺẼẸẾỀỂỄỆ"
    "ÍÌỈĨỊ"
    "ÓÒỎÕỌỐỒỔỖỘỚỜỞỠỢ"
    "ÚÙỦŨỤỨỪỬỮỰ"
    "ÝỲỶỸỴ"
)

_UNACCENTED_TOKENS = frozenset(
    """
    khong duoc trong cua benh dieu tri nghien cuu ho tro quan ly nguyen nhan
    ket luan khuyen nghi thiet bi tuan hoan lam sang thuoc huyet dong phuong
    phap chuan doan danh gia can thiep nguy co nguoi cham soc cap cuu phan loai
    bieu hien theo doi bang chung muc tieu giai phap dieu duong hoi suc tim mach
    noi khoa ngoai khoa trien vong tuong lai cau truc luu luong thuc hanh
    """.split()
)

_UNACCENTED_PHRASES = tuple(
    """
    tong quan
    dieu tri
    nghien cuu
    ho tro
    tuan hoan
    lam sang
    chan doan
    khuyen nghi
    ket luan
    benh nhan
    nguyen nhan
    phan loai
    danh gia
    thuc hanh
    huyet dong
    thiet bi
    bang chung
    hoi suc
    tim mach
    """.strip().splitlines()
)
_UNACCENTED_PHRASES = tuple(item.strip() for item in _UNACCENTED_PHRASES)

_ENGLISH_COMMON = frozenset(
    """
    the and of to in for with on as by from were was is are be been this that
    patients patient study trial treatment clinical early delayed standard
    strategy outcomes mortality therapy renal replacement after within
    compared group groups results investigators should may can
    """.split()
)

_INVALID_NONCHARACTERS = {"\ufffe", "\uffff"}
_SUSPICIOUS_JOINED = re.compile(
    r"\b(?:mứcđộ|độho|hỗtrợ|điềutrị|việcai|lưulưu|thuốcvận)\w*\b",
    flags=re.IGNORECASE,
)
_DUPLICATE_WORD = re.compile(
    r"\b([A-Za-zÀ-ỹĐđ]{3,})\s+\1\b",
    flags=re.IGNORECASE,
)
_WORD_PATTERN = re.compile(r"[A-Za-zÀ-ỹĐđ]+", flags=re.UNICODE)
_SENTENCE_PATTERN = re.compile(r"[^.!?\n]+[.!?]?", flags=re.UNICODE)


@dataclass(slots=True)
class TextFieldRef:
    """Mutable reference to one user-visible generated string."""

    path: str
    kind: str
    text: str
    setter: Callable[[str], None]


def normalize_unicode_text(text: str) -> str:
    """Normalize safe whitespace and Unicode without adding Vietnamese accents."""
    normalized = unicodedata.normalize("NFC", text)
    normalized = normalized.replace("\u200b", "").replace("\ufeff", "")
    normalized = normalized.replace("\u00a0", " ")
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r"\n[ \t]+", "\n", normalized)
    return normalized.strip()


def _invalid_unicode_count(text: str) -> int:
    count = sum(text.count(value) for value in _INVALID_NONCHARACTERS)
    for character in text:
        category = unicodedata.category(character)
        if category == "Cs":
            count += 1
        elif category == "Cc" and character not in {"\n", "\r", "\t"}:
            count += 1
    return count


def _metrics(text: str) -> dict[str, int | float]:
    normalized = unicodedata.normalize("NFC", text)
    words = [item.casefold() for item in _WORD_PATTERN.findall(normalized)]
    alphabetic_count = sum(character.isalpha() for character in normalized)
    diacritic_count = sum(character in _VIETNAMESE_DIACRITICS for character in normalized)
    cues = sum(word in _UNACCENTED_TOKENS for word in words)
    lowered = " ".join(words)
    phrases = sum(lowered.count(phrase) for phrase in _UNACCENTED_PHRASES)
    english = sum(word in _ENGLISH_COMMON for word in words)
    return {
        "word_count": len(words),
        "alphabetic_count": alphabetic_count,
        "diacritic_count": diacritic_count,
        "diacritic_density": (
            round(diacritic_count / alphabetic_count, 6)
            if alphabetic_count
            else 0.0
        ),
        "unaccented_cue_count": cues,
        "unaccented_phrase_count": phrases,
        "english_common_count": english,
        "invalid_unicode_count": _invalid_unicode_count(normalized),
    }


def _window_texts(text: str, size: int = 80, step: int = 40) -> Iterable[str]:
    words = text.split()
    if len(words) <= size:
        yield text
        return
    for start in range(0, len(words), step):
        window = words[start:start + size]
        if len(window) < 25:
            break
        yield " ".join(window)


def _has_long_english_sentence(text: str) -> tuple[bool, int]:
    longest = 0
    for sentence in _SENTENCE_PATTERN.findall(text):
        words = [item.casefold() for item in _WORD_PATTERN.findall(sentence)]
        if len(words) < 12:
            continue
        english_count = sum(item in _ENGLISH_COMMON for item in words)
        longest = max(longest, len(words))
        if english_count >= 5 and english_count / len(words) >= 0.28:
            return True, len(words)
    return False, longest


def inspect_text(path: str, text: str, *, kind: str) -> list[LanguageIssue]:
    """Inspect one generated field and return privacy-safe issues."""
    issues: list[LanguageIssue] = []
    values = _metrics(text)

    if values["invalid_unicode_count"]:
        issues.append(
            LanguageIssue(
                field_path=path,
                issue_type="invalid_unicode",
                severity="blocker",
                metrics=values,
            )
        )

    if _SUSPICIOUS_JOINED.search(text):
        issues.append(
            LanguageIssue(
                field_path=path,
                issue_type="suspicious_joined_words",
                severity="error",
                metrics=values,
            )
        )

    if _DUPLICATE_WORD.search(text):
        issues.append(
            LanguageIssue(
                field_path=path,
                issue_type="duplicate_word",
                severity="error",
                metrics=values,
            )
        )

    if kind == "heading":
        word_count = int(values["word_count"])
        cue_count = int(values["unaccented_cue_count"])
        phrase_count = int(values["unaccented_phrase_count"])
        diacritic_count = int(values["diacritic_count"])
        density = float(values["diacritic_density"])
        if density < 0.06 and (
            phrase_count >= 1
            or cue_count >= 3
            or (word_count >= 4 and cue_count >= 2 and diacritic_count == 0)
        ):
            issues.append(
                LanguageIssue(
                    field_path=path,
                    issue_type="vietnamese_without_diacritics",
                    severity="error",
                    metrics=values,
                )
            )
    else:
        short_density = float(values["diacritic_density"])
        short_cues = int(values["unaccented_cue_count"])
        short_phrases = int(values["unaccented_phrase_count"])
        short_words = int(values["word_count"])
        if (
            4 <= short_words < 25
            and short_density < 0.06
            and (short_phrases >= 1 or short_cues >= 3)
        ):
            issues.append(
                LanguageIssue(
                    field_path=path,
                    issue_type="vietnamese_without_diacritics",
                    severity="error",
                    metrics=values,
                )
            )

        failing_windows = 0
        worst_cues = 0
        worst_phrases = 0
        for window in _window_texts(text):
            window_metrics = _metrics(window)
            cues = int(window_metrics["unaccented_cue_count"])
            phrases = int(window_metrics["unaccented_phrase_count"])
            density = float(window_metrics["diacritic_density"])
            if cues >= 6 and phrases >= 2 and density < 0.015:
                failing_windows += 1
                worst_cues = max(worst_cues, cues)
                worst_phrases = max(worst_phrases, phrases)

        if failing_windows:
            body_metrics = dict(values)
            body_metrics.update(
                {
                    "failing_windows": failing_windows,
                    "worst_window_cues": worst_cues,
                    "worst_window_phrases": worst_phrases,
                }
            )
            issues.append(
                LanguageIssue(
                    field_path=path,
                    issue_type="vietnamese_without_diacritics",
                    severity="error",
                    metrics=body_metrics,
                )
            )

        has_english, sentence_words = _has_long_english_sentence(text)
        if has_english:
            english_metrics = dict(values)
            english_metrics["english_sentence_words"] = sentence_words
            issues.append(
                LanguageIssue(
                    field_path=path,
                    issue_type="long_untranslated_english",
                    severity="error",
                    metrics=english_metrics,
                )
            )

    # De-duplicate issue types for the same field.
    unique: dict[tuple[str, str], LanguageIssue] = {}
    for issue in issues:
        unique[(issue.field_path, issue.issue_type)] = issue
    return list(unique.values())


def _status(issues: list[LanguageIssue]) -> str:
    if any(item.severity == "blocker" for item in issues):
        return "BLOCKED"
    if any(item.severity == "error" for item in issues):
        return "REPAIR_REQUIRED"
    if issues:
        return "WARNING"
    return "PASSED"


def build_report(
    refs: list[TextFieldRef],
    *,
    requested_language: str,
    repaired_fields: int = 0,
) -> LanguageIntegrityReport:
    """Validate a set of mutable text field references."""
    if not is_vietnamese_language(requested_language):
        return LanguageIntegrityReport(
            policy_version=LANGUAGE_POLICY_VERSION,
            requested_language=requested_language,
            status="PASSED",
            checked_fields=0,
            passed_fields=0,
            warning_fields=0,
            failed_fields=0,
            repaired_fields=repaired_fields,
            issues=[],
        )

    issues: list[LanguageIssue] = []
    for ref in refs:
        issues.extend(inspect_text(ref.path, ref.text, kind=ref.kind))

    warning_paths = {
        item.field_path for item in issues if item.severity == "warning"
    }
    failed_paths = {
        item.field_path for item in issues if item.severity in {"error", "blocker"}
    }
    passed = max(0, len(refs) - len(warning_paths | failed_paths))
    return LanguageIntegrityReport(
        policy_version=LANGUAGE_POLICY_VERSION,
        requested_language=requested_language,
        status=_status(issues),
        checked_fields=len(refs),
        passed_fields=passed,
        warning_fields=len(warning_paths - failed_paths),
        failed_fields=len(failed_paths),
        repaired_fields=repaired_fields,
        issues=issues,
    )


def _add_string_ref(
    refs: list[TextFieldRef],
    *,
    path: str,
    kind: str,
    value: str | None,
    setter: Callable[[str], None],
) -> None:
    if isinstance(value, str) and value.strip():
        refs.append(TextFieldRef(path=path, kind=kind, text=value, setter=setter))


def _block_refs(block: object, prefix: str) -> list[TextFieldRef]:
    refs: list[TextFieldRef] = []
    for field_name in ("text", "bold_text", "label", "title", "caption", "source_note", "alt_text"):
        value = getattr(block, field_name, None)
        kind = (
            "heading"
            if field_name in {"title", "caption", "bold_text", "label"}
            else "body"
        )
        _add_string_ref(
            refs,
            path=f"{prefix}.{field_name}",
            kind=kind,
            value=value,
            setter=lambda new, obj=block, name=field_name: setattr(obj, name, new),
        )

    headers = getattr(block, "headers", None)
    if isinstance(headers, list):
        for index, value in enumerate(headers):
            _add_string_ref(
                refs,
                path=f"{prefix}.headers[{index}]",
                kind="heading",
                value=value,
                setter=lambda new, values=headers, position=index: values.__setitem__(position, new),
            )

    rows = getattr(block, "rows", None)
    if isinstance(rows, list):
        for row_index, row in enumerate(rows):
            for column_index, value in enumerate(row):
                _add_string_ref(
                    refs,
                    path=f"{prefix}.rows[{row_index}][{column_index}]",
                    kind=("heading" if len(str(value).split()) < 25 else "body"),
                    value=value,
                    setter=lambda new, values=row, position=column_index: values.__setitem__(position, new),
                )
    return refs


def chapter_plan_refs(plan: ChapterPlan) -> list[TextFieldRef]:
    refs: list[TextFieldRef] = []
    _add_string_ref(
        refs,
        path="chapter_plan.review_title",
        kind="heading",
        value=plan.review_title,
        setter=lambda new: setattr(plan, "review_title", new),
    )
    for index, chapter in enumerate(plan.chapters):
        prefix = f"chapter_plan.chapters[{index}]"
        _add_string_ref(
            refs,
            path=f"{prefix}.title",
            kind="heading",
            value=chapter.title,
            setter=lambda new, item=chapter: setattr(item, "title", new),
        )
        _add_string_ref(
            refs,
            path=f"{prefix}.purpose",
            kind="heading",
            value=chapter.purpose,
            setter=lambda new, item=chapter: setattr(item, "purpose", new),
        )
        for topic_index, topic in enumerate(chapter.required_topics):
            _add_string_ref(
                refs,
                path=f"{prefix}.required_topics[{topic_index}]",
                kind="heading",
                value=topic,
                setter=lambda new, values=chapter.required_topics, position=topic_index: values.__setitem__(position, new),
            )
    return refs


def chapter_draft_refs(draft: ChapterDraft) -> list[TextFieldRef]:
    refs: list[TextFieldRef] = []
    _add_string_ref(
        refs,
        path=f"chapters.{draft.chapter_id}.title",
        kind="heading",
        value=draft.title,
        setter=lambda new: setattr(draft, "title", new),
    )
    for index, block in enumerate(draft.blocks):
        refs.extend(_block_refs(block, f"chapters.{draft.chapter_id}.blocks[{index}]"))
    for section_index, section in enumerate(draft.subsections):
        prefix = f"chapters.{draft.chapter_id}.subsections[{section_index}]"
        _add_string_ref(
            refs,
            path=f"{prefix}.title",
            kind="heading",
            value=section.title,
            setter=lambda new, item=section: setattr(item, "title", new),
        )
        for block_index, block in enumerate(section.blocks):
            refs.extend(_block_refs(block, f"{prefix}.blocks[{block_index}]"))
    return refs


def review_spec_refs(spec: ReviewSpec) -> list[TextFieldRef]:
    refs: list[TextFieldRef] = []
    for name in ("title", "subtitle", "short_title"):
        _add_string_ref(
            refs,
            path=f"review_spec.{name}",
            kind="heading",
            value=getattr(spec, name),
            setter=lambda new, obj=spec, field_name=name: setattr(obj, field_name, new),
        )
    for section_index, section in enumerate(spec.sections):
        prefix = f"review_spec.sections[{section_index}]"
        _add_string_ref(
            refs,
            path=f"{prefix}.title",
            kind="heading",
            value=section.title,
            setter=lambda new, item=section: setattr(item, "title", new),
        )
        for block_index, block in enumerate(section.blocks):
            refs.extend(_block_refs(block, f"{prefix}.blocks[{block_index}]"))
    return refs


def merge_language_reports(
    reports: Iterable[LanguageIntegrityReport],
    *,
    requested_language: str,
) -> LanguageIntegrityReport:
    """Merge stage reports into one final privacy-safe run report."""
    values = list(reports)
    issues = [issue for report in values for issue in report.issues]
    return LanguageIntegrityReport(
        policy_version=LANGUAGE_POLICY_VERSION,
        requested_language=requested_language,
        status=_status(issues),
        checked_fields=sum(item.checked_fields for item in values),
        passed_fields=sum(item.passed_fields for item in values),
        warning_fields=sum(item.warning_fields for item in values),
        failed_fields=sum(item.failed_fields for item in values),
        repaired_fields=sum(item.repaired_fields for item in values),
        issues=issues,
    )
