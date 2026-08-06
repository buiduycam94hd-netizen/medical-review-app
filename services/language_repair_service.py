"""Constrained AI repair for generated Vietnamese text in RC3."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Generic, TypeVar

from pydantic import BaseModel

from core.language_policy import MAX_LANGUAGE_REPAIR_ATTEMPTS
from schemas.chapter_synthesis_schema import ChapterDraft, ChapterPlan
from schemas.language_integrity_schema import (
    LanguageIntegrityReport,
    LanguageRepairAudit,
    LanguageRepairResponse,
)
from schemas.review_schema import ReviewSpec
from services.gemini_client import StructuredAIClient
from services.language_integrity_service import (
    TextFieldRef,
    build_report,
    chapter_draft_refs,
    chapter_plan_refs,
    inspect_text,
    normalize_unicode_text,
    review_spec_refs,
)
from services.medical_invariant_service import (
    build_medical_invariant_fingerprint,
    medical_invariants_preserved,
)
from services.prompt_loader import load_prompt, render_prompt


ModelT = TypeVar("ModelT", bound=BaseModel)


class LanguageIntegrityError(RuntimeError):
    """Raised when generated content cannot satisfy the language gate safely."""

    def __init__(self, report: LanguageIntegrityReport) -> None:
        self.report = report
        failed = sorted({item.field_path for item in report.issues})
        preview = ", ".join(failed[:6])
        suffix = "..." if len(failed) > 6 else ""
        super().__init__(
            "LANGUAGE_INTEGRITY_FAILED: Nội dung tiếng Việt chưa đạt chuẩn "
            f"sau sửa tự động ({report.failed_fields} trường: {preview}{suffix})."
        )


class LanguageRepairService(Generic[ModelT]):
    """Validate and repair only failing generated fields, preserving invariants."""

    def __init__(
        self,
        *,
        client: StructuredAIClient,
        prompt_dir: str | Path,
        model_name: str,
        max_attempts: int = MAX_LANGUAGE_REPAIR_ATTEMPTS,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1.")
        self.client = client
        self.prompt_dir = Path(prompt_dir)
        self.model_name = model_name
        self.max_attempts = max_attempts

    def _repair_prompt(
        self,
        *,
        language: str,
        field: TextFieldRef,
        issue_types: list[str],
    ) -> str:
        template = load_prompt(self.prompt_dir, "language_repair.txt")
        fingerprint = build_medical_invariant_fingerprint(field.text)
        return render_prompt(
            template,
            language=language,
            field_path=field.path,
            field_kind=field.kind,
            issue_types=", ".join(issue_types),
            invariant_manifest_json=json.dumps(
                fingerprint.as_payload(),
                ensure_ascii=False,
                indent=2,
            ),
            original_text=field.text,
        )

    def _repair_field(
        self,
        *,
        language: str,
        field: TextFieldRef,
        issue_types: list[str],
    ) -> LanguageRepairAudit:
        before = field.text
        before_fp = build_medical_invariant_fingerprint(before)
        after = before
        attempts = 0
        accepted = False

        for attempts in range(1, self.max_attempts + 1):
            response = self.client.generate_structured(
                self._repair_prompt(
                    language=language,
                    field=field,
                    issue_types=issue_types,
                ),
                LanguageRepairResponse,
                temperature=0.0,
            )
            candidate = normalize_unicode_text(response.repaired_text)
            invariants_ok = medical_invariants_preserved(before, candidate)
            provider_acknowledged = all(
                (
                    response.changed_language_only,
                    response.preserved_numbers,
                    response.preserved_citations,
                    response.preserved_medical_entities,
                )
            )
            remaining = inspect_text(field.path, candidate, kind=field.kind)
            if invariants_ok and provider_acknowledged and not remaining:
                after = candidate
                field.setter(candidate)
                field.text = candidate
                accepted = True
                break

        after_fp = build_medical_invariant_fingerprint(after)
        return LanguageRepairAudit(
            field_path=field.path,
            attempts=attempts,
            status="PASSED" if accepted else "BLOCKED",
            before_fingerprint=before_fp.digest,
            after_fingerprint=after_fp.digest,
            invariants_preserved=medical_invariants_preserved(before, after),
            model=self.model_name,
            issue_types=issue_types,
        )

    def _validate_and_repair_refs(
        self,
        *,
        refs: list[TextFieldRef],
        language: str,
    ) -> tuple[LanguageIntegrityReport, list[LanguageRepairAudit]]:
        # Safe normalization is deterministic and does not add accents.
        for field in refs:
            normalized = normalize_unicode_text(field.text)
            if normalized != field.text:
                field.setter(normalized)
                field.text = normalized

        initial = build_report(refs, requested_language=language)
        if initial.status == "PASSED":
            return initial, []

        by_path: dict[str, list[str]] = {}
        for issue in initial.issues:
            if issue.severity in {"error", "blocker"}:
                by_path.setdefault(issue.field_path, []).append(issue.issue_type)

        audits: list[LanguageRepairAudit] = []
        for field in refs:
            issue_types = list(dict.fromkeys(by_path.get(field.path, [])))
            if issue_types:
                audits.append(
                    self._repair_field(
                        language=language,
                        field=field,
                        issue_types=issue_types,
                    )
                )

        final = build_report(
            refs,
            requested_language=language,
            repaired_fields=sum(item.status == "PASSED" for item in audits),
        )
        if final.status != "PASSED":
            raise LanguageIntegrityError(final)
        if any(not item.invariants_preserved for item in audits):
            blocked = final.model_copy(update={"status": "BLOCKED"})
            raise LanguageIntegrityError(blocked)
        return final, audits

    def validate_and_repair_plan(
        self,
        plan: ChapterPlan,
        *,
        language: str,
    ) -> tuple[ChapterPlan, LanguageIntegrityReport, list[LanguageRepairAudit]]:
        result = plan.model_copy(deep=True)
        report, audits = self._validate_and_repair_refs(
            refs=chapter_plan_refs(result),
            language=language,
        )
        return result, report, audits

    def validate_and_repair_chapter(
        self,
        draft: ChapterDraft,
        *,
        language: str,
    ) -> tuple[ChapterDraft, LanguageIntegrityReport, list[LanguageRepairAudit]]:
        result = draft.model_copy(deep=True)
        report, audits = self._validate_and_repair_refs(
            refs=chapter_draft_refs(result),
            language=language,
        )
        return result, report, audits

    def validate_and_repair_review_spec(
        self,
        spec: ReviewSpec,
        *,
        language: str,
    ) -> tuple[ReviewSpec, LanguageIntegrityReport, list[LanguageRepairAudit]]:
        result = spec.model_copy(deep=True)
        report, audits = self._validate_and_repair_refs(
            refs=review_spec_refs(result),
            language=language,
        )
        return result, report, audits
