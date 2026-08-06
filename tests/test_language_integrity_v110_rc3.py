"""Regression tests for the RC3 Vietnamese Language Integrity Gate."""

from __future__ import annotations

from pathlib import Path

import pytest

from renderer.docx_renderer import LanguageIntegrityExportError, render_review
from schemas.chapter_synthesis_schema import ChapterPlan, ChapterPlanItem
from schemas.language_integrity_schema import LanguageIntegrityReport
from schemas.review_schema import ParagraphBlock, ReviewSpec, SectionSpec
from services.gemini_client import MockStructuredClient
from services.language_integrity_service import inspect_text
from services.language_repair_service import (
    LanguageIntegrityError,
    LanguageRepairService,
)
from services.medical_invariant_service import medical_invariants_preserved
from tests.test_hierarchical_synthesis_v110 import _run_project


UNACCENTED_BODY = (
    "Ho tro tuan ho co hoc tam thoi qua da la mot phuong thuc quan trong "
    "giup on dinh huyet dong va tang cuong tuoi mau cac co quan dich trong "
    "tinh trang soc tim. Tuy nhien, viec chi dinh cac thiet bi nay can duoc "
    "can nhac ky luong va chi nen xem xet o nhung benh nhan co kha nang hoi "
    "phuc co tim hoac du dieu kien de su dung thiet bi ho tro that trai."
)


def test_heading_gate_distinguishes_valid_vietnamese_and_acronyms():
    assert not inspect_text(
        "heading",
        "Tổng quan và định nghĩa sốc tim",
        kind="heading",
    )
    assert not inspect_text(
        "heading",
        "VA-ECMO trong sốc tim",
        kind="heading",
    )
    issues = inspect_text(
        "heading",
        "Tong quan va dinh nghia soc tim",
        kind="heading",
    )
    assert {item.issue_type for item in issues} == {
        "vietnamese_without_diacritics"
    }


def test_body_window_gate_detects_mid_chapter_loss_of_diacritics():
    mixed = (
        "Sốc tim là một cấp cứu có tỷ lệ tử vong cao và cần xử trí sớm. "
        + UNACCENTED_BODY
    )
    issues = inspect_text("chapter.body", mixed, kind="body")
    assert "vietnamese_without_diacritics" in {
        item.issue_type for item in issues
    }


def test_unicode_and_long_english_are_repair_required():
    unicode_issues = inspect_text(
        "table.caption",
        "P\ufffevalue và Hodges\ufffeLehmann",
        kind="body",
    )
    assert "invalid_unicode" in {item.issue_type for item in unicode_issues}

    english_issues = inspect_text(
        "paragraph",
        (
            "Clinicians were instructed to start renal replacement therapy "
            "as soon as possible and within 12 hours after patients had met "
            "full eligibility criteria."
        ),
        kind="body",
    )
    assert "long_untranslated_english" in {
        item.issue_type for item in english_issues
    }


def test_medical_invariants_reject_changed_numbers_and_preserve_accents():
    before = "Tỷ lệ tử vong 47.8%, RR 0.98; VA-ECMO được xem xét."
    language_only = "Tỷ lệ tử vong 47.8%, RR 0.98; VA-ECMO được xem xét."
    changed = "Tỷ lệ tử vong 49.0%, RR 0.98; VA-ECMO được xem xét."

    assert medical_invariants_preserved(before, language_only)
    assert not medical_invariants_preserved(before, changed)


def test_plan_repair_is_field_scoped_and_passes_gate():
    client = MockStructuredClient()
    service = LanguageRepairService(
        client=client,
        prompt_dir=Path(__file__).resolve().parents[1] / "prompts",
        model_name="mock",
    )
    plan = ChapterPlan(
        review_title="Tong quan va dinh nghia soc tim",
        chapters=[
            ChapterPlanItem(
                chapter_id="chapter_01",
                title="Dieu tri va ho tro tuan hoan",
                purpose="Tổng hợp chiến lược xử trí dựa trên bằng chứng.",
                target_word_count=500,
            ),
            ChapterPlanItem(
                chapter_id="chapter_02",
                title="Theo dõi và tiên lượng",
                purpose="Đánh giá theo dõi và tiên lượng.",
                target_word_count=500,
            ),
            ChapterPlanItem(
                chapter_id="chapter_03",
                title="Giới hạn bằng chứng",
                purpose="Mô tả giới hạn của tài liệu nguồn.",
                target_word_count=500,
            ),
        ],
    )

    repaired, report, audits = service.validate_and_repair_plan(
        plan,
        language="vi",
    )

    assert report.status == "PASSED"
    assert report.repaired_fields == 2
    assert len(audits) == 2
    assert repaired.review_title == "Tổng quan và định nghĩa sốc tim"
    assert repaired.chapters[0].title == "Điều trị và hỗ trợ tuần hoàn"



def test_repair_that_changes_protected_number_is_rejected():
    from schemas.language_integrity_schema import LanguageRepairResponse

    class ChangingClient:
        def generate_structured(self, prompt, model_type, *, temperature=0.1):
            del prompt, temperature
            assert model_type is LanguageRepairResponse
            return LanguageRepairResponse(
                repaired_text="Tổng quan sốc tim với tỷ lệ tử vong 49.0%.",
                changed_language_only=True,
                preserved_numbers=True,
                preserved_citations=True,
                preserved_medical_entities=True,
            )

        def get_call_metrics(self):
            return []

        def close(self):
            return None

    plan = ChapterPlan(
        review_title="Tong quan soc tim voi ty le tu vong 47.8%.",
        chapters=[
            ChapterPlanItem(
                chapter_id=f"chapter_{index:02d}",
                title="Theo dõi và tiên lượng",
                purpose="Đánh giá bằng chứng.",
                target_word_count=500,
            )
            for index in range(1, 4)
        ],
    )
    service = LanguageRepairService(
        client=ChangingClient(),
        prompt_dir=Path(__file__).resolve().parents[1] / "prompts",
        model_name="changing-test",
    )

    with pytest.raises(LanguageIntegrityError):
        service.validate_and_repair_plan(plan, language="vi")

def test_strict_docx_export_blocks_failed_language_report(tmp_path):
    spec = ReviewSpec(
        title="Tong quan soc tim",
        sections=[
            SectionSpec(
                title="Ket luan",
                level=1,
                blocks=[
                    ParagraphBlock(type="paragraph", text=UNACCENTED_BODY)
                ],
            )
        ],
    )
    report = LanguageIntegrityReport(
        policy_version="vi-1",
        requested_language="vi",
        status="REPAIR_REQUIRED",
        checked_fields=3,
        passed_fields=0,
        warning_fields=0,
        failed_fields=3,
    )

    with pytest.raises(LanguageIntegrityExportError):
        render_review(
            spec,
            tmp_path / "blocked.docx",
            language_report=report,
            strict_language=True,
        )


def test_pipeline_persists_language_report_and_strict_metrics(tmp_path):
    repository, _, _, job, _, _ = _run_project(tmp_path, max_chunks=40)
    completed = repository.get_job(job.job_id)
    artifact = repository.get_artifact(job.job_id, "language_integrity")
    audit = repository.get_artifact(job.job_id, "language_repair_audit")

    assert completed is not None and completed.status == "completed"
    assert completed.metrics["language_integrity_passed"] == 1
    assert completed.metrics["language_fields_failed"] == 0
    assert artifact is not None
    assert audit is not None
    report = LanguageIntegrityReport.model_validate_json(
        artifact[0].read_text(encoding="utf-8")
    )
    assert report.status == "PASSED"
