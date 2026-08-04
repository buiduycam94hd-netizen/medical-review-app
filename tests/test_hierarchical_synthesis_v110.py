"""Tests for full-coverage hierarchical synthesis in v1.1."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from docx import Document

from core.ai_settings import AISettings
from schemas.chapter_synthesis_schema import ChapterPlan, ReviewBundle
from schemas.project_schema import ProjectCreate
from schemas.synthesis_request_schema import SynthesisRequest
from services.cache_service import CacheService
from services.gemini_client import MockStructuredClient, _is_retryable_exception
from services.hierarchical_synthesis_service import (
    HierarchicalSynthesisService,
    detail_profile,
)
from services.multi_source_pipeline import process_project_job
from services.project_service import ProjectService
from storage.database import Database
from storage.repository import AppRepository


def _docx_bytes(paragraphs: int = 6, words_per_paragraph: int = 30) -> bytes:
    document = Document()
    sentence = "shock guideline diagnosis treatment monitoring evidence "
    for index in range(paragraphs):
        document.add_heading(f"Section {index + 1}", level=1)
        document.add_paragraph((sentence * words_per_paragraph).strip())
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _run_project(tmp_path: Path, *, max_chunks: int = 40):
    database = Database(tmp_path / "app.db")
    database.initialize()
    repository = AppRepository(database)
    project_service = ProjectService(repository, tmp_path / "projects")
    cache = CacheService(tmp_path / "cache", database)
    project = project_service.create_project(
        ProjectCreate(
            title="Long review",
            topic="Shock management",
            detail_level="tiêu chuẩn",
        )
    )
    project_service.add_source(
        project.project_id,
        original_name="long_guideline.docx",
        content=_docx_bytes(),
        media_type=(
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        ),
        role="primary",
        source_kind="guideline",
    )
    job = repository.create_job(
        project_id=project.project_id,
        mode="mock",
        fail_on_warning=False,
    )
    settings = AISettings(
        api_key=None,
        model="mock",
        mock_ai=True,
        temperature=0.1,
        max_chunk_chars=1000,
        max_chunks=max_chunks,
    )
    request = SynthesisRequest(
        topic=project.topic,
        audience=project.audience,
        language=project.language,
        detail_level=project.detail_level,
        max_chunk_chars=1000,
        max_chunks=max_chunks,
    )
    process_project_job(
        repository=repository,
        cache=cache,
        job_id=job.job_id,
        request=request,
        settings=settings,
        api_key=None,
    )
    return repository, cache, project, job, settings, request


def test_detail_profiles_are_explicit():
    assert detail_profile("tóm tắt") == (3500, 5, 7)
    assert detail_profile("tiêu chuẩn") == (6500, 7, 10)
    assert detail_profile("chuyên sâu") == (10000, 9, 14)


def test_mock_chapter_plan_is_normalized_and_source_aware():
    service = HierarchicalSynthesisService(
        MockStructuredClient(),
        Path(__file__).resolve().parents[1] / "prompts",
    )
    request = SynthesisRequest(topic="Shock", detail_level="chuyên sâu")
    plan = service.create_chapter_plan(
        request=request,
        source_catalog=[
            {
                "source_file": "guideline.pdf",
                "page_count": 100,
                "chunk_count": 20,
                "sampled_chunks": [],
            }
        ],
    )

    assert isinstance(plan, ChapterPlan)
    assert len(plan.chapters) >= 9
    assert [item.chapter_id for item in plan.chapters] == [
        f"chapter_{index:02d}" for index in range(1, len(plan.chapters) + 1)
    ]
    assert 8500 <= plan.target_word_count <= 11500


def test_pipeline_processes_every_chunk_and_persists_bundle(tmp_path):
    repository, _, _, job, _, _ = _run_project(tmp_path, max_chunks=40)
    completed = repository.get_job(job.job_id)

    assert completed is not None
    assert completed.status == "completed"
    assert completed.metrics["chunks_total"] >= 4
    assert completed.metrics["chunks_processed"] == completed.metrics["chunks_total"]
    assert completed.metrics["chunk_coverage_ratio"] == 1.0
    assert completed.metrics["evidence_units"] == completed.metrics["chunks_total"]
    assert completed.metrics["chapters_completed"] == completed.metrics["chapters_planned"]

    bundle_artifact = repository.get_artifact(job.job_id, "review_bundle")
    coverage_artifact = repository.get_artifact(job.job_id, "coverage_report")
    plan_artifact = repository.get_artifact(job.job_id, "chapter_plan")
    generation_artifact = repository.get_artifact(job.job_id, "generation_metrics")
    assert bundle_artifact and coverage_artifact and plan_artifact and generation_artifact

    bundle = ReviewBundle.model_validate_json(
        bundle_artifact[0].read_text(encoding="utf-8")
    )
    assert bundle.coverage.omitted_chunks == 0
    assert len(bundle.chapters) == bundle.coverage.chapters_completed
    assert len(bundle.review_spec.sections) >= len(bundle.chapters)
    assert all(item.source_file == "long_guideline.docx" for item in bundle.evidence_units)


def test_pipeline_never_silently_truncates_over_safety_cap(tmp_path):
    repository, _, _, job, _, _ = _run_project(tmp_path, max_chunks=2)
    failed = repository.get_job(job.job_id)

    assert failed is not None
    assert failed.status == "failed"
    assert "không cắt âm thầm" in (failed.error or "")
    chunk_catalog = Path(repository.get_project(job.project_id).workspace_path) / "runs" / job.job_id / "chunk_catalog.json"
    catalog = json.loads(chunk_catalog.read_text(encoding="utf-8"))
    assert len(catalog) > 2


def test_retry_reuses_plan_evidence_and_chapter_cache(tmp_path):
    repository, cache, project, first_job, settings, request = _run_project(
        tmp_path,
        max_chunks=40,
    )
    first = repository.get_job(first_job.job_id)
    assert first is not None and first.status == "completed"

    second_job = repository.create_job(
        project_id=project.project_id,
        mode="mock",
        fail_on_warning=False,
    )
    process_project_job(
        repository=repository,
        cache=cache,
        job_id=second_job.job_id,
        request=request,
        settings=settings,
        api_key=None,
    )
    second = repository.get_job(second_job.job_id)

    assert second is not None and second.status == "completed"
    assert second.metrics["plan_cache_hit"] == 1
    assert second.metrics["evidence_cache_hits"] == second.metrics["chunks_total"]
    assert second.metrics["chapter_cache_hits"] == second.metrics["chapters_planned"]
    assert second.metrics["ai_calls"] == 0


def test_retryable_error_detection_is_conservative():
    assert _is_retryable_exception(RuntimeError("HTTP 429 RESOURCE_EXHAUSTED"))
    assert _is_retryable_exception(RuntimeError("503 UNAVAILABLE"))
    assert not _is_retryable_exception(ValueError("invalid local schema"))
