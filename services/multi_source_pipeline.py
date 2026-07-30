"""Persistent multi-source project pipeline with deterministic local cache."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from core.ai_settings import AISettings
from renderer.docx_renderer import render_review
from schemas.project_schema import JobRecord, ProjectRecord, SourceRecord
from schemas.quality_gate_schema import QualityGateReport
from schemas.review_schema import ReviewSpec
from schemas.source_document_schema import (
    PDFInspectionReport,
    PDFPageReport,
    SourceDocumentMetadata,
)
from schemas.synthesis_request_schema import SynthesisRequest
from schemas.synthesis_result_schema import ChunkSummary, GeneratedReview
from services.cache_service import (
    CacheService,
    PROCESSING_VERSION,
    PROMPT_VERSION,
)
from services.clinical_quality_gate import run_quality_gate
from services.gemini_client import GeminiStructuredClient, MockStructuredClient
from services.source_intake import inspect_source
from services.synthesis_service import SynthesisService
from storage.repository import AppRepository


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROMPT_DIR = PROJECT_ROOT / "prompts"


class JobCancelled(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ProjectRunPaths:
    root: Path
    combined_report_json: Path
    source_page_map_json: Path
    review_json: Path
    quality_json: Path
    output_docx: Path


def create_run_paths(project: ProjectRecord, job_id: str) -> ProjectRunPaths:
    root = Path(project.workspace_path) / "runs" / job_id
    root.mkdir(parents=True, exist_ok=False)
    return ProjectRunPaths(
        root=root,
        combined_report_json=root / "combined_inspection_report.json",
        source_page_map_json=root / "source_page_map.json",
        review_json=root / "review_spec.json",
        quality_json=root / "quality_gate_report.json",
        output_docx=root / "medical_review.docx",
    )


def _check_cancel(repository: AppRepository, job_id: str) -> None:
    job = repository.get_job(job_id)

    if job is None:
        raise JobCancelled("Job no longer exists.")

    if job.cancel_requested:
        raise JobCancelled("Job was cancelled by the user.")


def _combined_report(
    project: ProjectRecord,
    sources: list[SourceRecord],
    reports: list[PDFInspectionReport],
) -> tuple[PDFInspectionReport, list[dict[str, object]]]:
    pages: list[PDFPageReport] = []
    page_map: list[dict[str, object]] = []
    global_page = 0

    for source, report in zip(sources, reports, strict=True):
        for page in report.pages:
            global_page += 1
            pages.append(
                page.model_copy(
                    update={
                        "page_number": global_page,
                        "text": (
                            f"[SOURCE={source.original_name}; "
                            f"SOURCE_PAGE={page.page_number}]\n{page.text}"
                            if page.text
                            else ""
                        ),
                        "thumbnail_path": None,
                    }
                )
            )
            page_map.append(
                {
                    "global_page": global_page,
                    "source_id": source.source_id,
                    "source_file": source.original_name,
                    "source_page": page.page_number,
                }
            )

    digest = hashlib.sha256(
        "|".join(source.sha256 for source in sources).encode("utf-8")
    ).hexdigest()
    metadata = SourceDocumentMetadata(
        source_path=str(Path(project.workspace_path)),
        file_name=f"project_{project.project_id}_multi_source",
        file_size_bytes=sum(source.size_bytes for source in sources),
        sha256=digest,
        page_count=len(pages),
        title=project.title,
        author="Multiple project sources",
        inspected_at_utc=SourceDocumentMetadata.inspected_now(),
    )
    return (
        PDFInspectionReport(
            metadata=metadata,
            document_kind=(
                "empty"
                if not pages
                else "text"
                if all(page.kind == "text" for page in pages)
                else "scanned"
                if all(page.kind == "scanned" for page in pages)
                else "mixed"
            ),
            text_page_count=sum(page.kind == "text" for page in pages),
            scanned_page_count=sum(page.kind == "scanned" for page in pages),
            mixed_page_count=sum(page.kind == "mixed" for page in pages),
            empty_page_count=sum(page.kind == "empty" for page in pages),
            total_text_character_count=sum(
                page.text_character_count for page in pages
            ),
            pages=pages,
            warnings=[
                "This combined report uses global page numbers. Use "
                "source_page_map.json to map them back to each source."
            ],
        ),
        page_map,
    )


def _source_report(
    repository: AppRepository,
    cache: CacheService,
    project: ProjectRecord,
    source: SourceRecord,
) -> tuple[PDFInspectionReport, bool]:
    key = cache.build_key(
        "intake",
        {
            "source_sha256": source.sha256,
            "extension": source.extension,
            "processing_version": PROCESSING_VERSION,
        },
    )
    cached = cache.load_json("intake", key)
    cache_hit = cached is not None

    if cached is None:
        report = inspect_source(source.file_path)
        cache.save_json("intake", key, report.model_dump(mode="json"))
    else:
        report = PDFInspectionReport.model_validate(cached)

    report = report.model_copy(
        update={
            "metadata": report.metadata.model_copy(
                update={
                    "source_path": source.file_path,
                    "file_name": source.original_name,
                }
            )
        }
    )

    intake_path = (
        Path(project.workspace_path)
        / "intake"
        / f"{source.source_id}_inspection_report.json"
    )
    report.to_json_file(intake_path)
    repository.update_source_inspection(
        source.source_id,
        status="inspected",
        page_count=report.metadata.page_count,
        metadata={
            "title": report.metadata.title,
            "author": report.metadata.author,
            "document_kind": report.document_kind,
            "text_character_count": report.total_text_character_count,
            "warnings": report.warnings,
        },
        intake_json_path=intake_path,
    )
    return report, cache_hit


def _summary_quotas(source_count: int, max_chunks: int) -> list[int]:
    if source_count < 1:
        return []

    base, remainder = divmod(max_chunks, source_count)
    return [base + (1 if index < remainder else 0) for index in range(source_count)]


def _load_or_create_summaries(
    *,
    service: SynthesisService,
    cache: CacheService,
    source: SourceRecord,
    report: PDFInspectionReport,
    request: SynthesisRequest,
    quota: int,
    model_name: str,
) -> tuple[list[ChunkSummary], bool, bool]:
    if quota < 1 or report.total_text_character_count == 0:
        return [], False, False

    source_request = request.model_copy(update={"max_chunks": quota})
    key = cache.build_key(
        "source_summaries",
        {
            "source_sha256": source.sha256,
            "model": model_name,
            "prompt_version": PROMPT_VERSION,
            "processing_version": PROCESSING_VERSION,
            "topic": request.topic,
            "audience": request.audience,
            "language": request.language,
            "max_chunk_chars": request.max_chunk_chars,
            "quota": quota,
        },
    )
    cached = cache.load_json("source_summaries", key)

    if cached is not None:
        payload = dict(cached)
        summaries = [
            ChunkSummary.model_validate(item).model_copy(
                update={"source_file": source.original_name}
            )
            for item in payload.get("summaries", [])
        ]
        return summaries, bool(payload.get("truncated")), True

    summaries, truncated = service.summarize_chunks(report, source_request)
    cache.save_json(
        "source_summaries",
        key,
        {
            "summaries": [item.model_dump(mode="json") for item in summaries],
            "truncated": truncated,
        },
    )
    return summaries, truncated, False


def _load_or_create_review(
    *,
    service: SynthesisService,
    cache: CacheService,
    combined_report: PDFInspectionReport,
    request: SynthesisRequest,
    summaries: list[ChunkSummary],
    chunks_truncated: bool,
    model_name: str,
) -> tuple[GeneratedReview, bool]:
    summary_digest = hashlib.sha256(
        json.dumps(
            [item.model_dump(mode="json") for item in summaries],
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    key = cache.build_key(
        "review_synthesis",
        {
            "summary_digest": summary_digest,
            "model": model_name,
            "prompt_version": PROMPT_VERSION,
            "processing_version": PROCESSING_VERSION,
            "topic": request.topic,
            "audience": request.audience,
            "language": request.language,
            "detail_level": request.detail_level,
        },
    )
    cached = cache.load_json("review_synthesis", key)

    if cached is not None:
        return GeneratedReview.model_validate(cached), True

    review = service.synthesize_review(
        report=combined_report,
        request=request,
        summaries=summaries,
        chunks_truncated=chunks_truncated,
    )
    cache.save_json(
        "review_synthesis",
        key,
        review.model_dump(mode="json"),
    )
    return review, False


def process_project_job(
    *,
    repository: AppRepository,
    cache: CacheService,
    job_id: str,
    request: SynthesisRequest,
    settings: AISettings,
    api_key: str | None,
) -> None:
    """Run a persistent multi-source project job."""
    job = repository.get_job(job_id)

    if job is None:
        return

    project = repository.get_project(job.project_id)

    if project is None:
        repository.update_job(
            job_id,
            status="failed",
            stage="failed",
            progress=100,
            message="Project no longer exists.",
            error="Project not found.",
        )
        return

    run_paths: ProjectRunPaths | None = None

    try:
        sources = repository.list_sources(
            project.project_id,
            enabled_only=True,
        )

        if not sources:
            raise RuntimeError("Project has no enabled sources.")

        repository.set_project_status(project.project_id, "processing")
        repository.update_job(
            job_id,
            status="running",
            stage="source_intake",
            progress=5,
            message=f"Đang kiểm tra {len(sources)} nguồn.",
        )
        run_paths = create_run_paths(project, job_id)
        reports: list[PDFInspectionReport] = []
        intake_cache_hits = 0

        for index, source in enumerate(sources, start=1):
            _check_cancel(repository, job_id)
            repository.update_job(
                job_id,
                progress=5 + int(20 * index / len(sources)),
                message=f"Đang kiểm tra nguồn {index}/{len(sources)}.",
            )

            try:
                report, hit = _source_report(
                    repository,
                    cache,
                    project,
                    source,
                )
                reports.append(report)
                intake_cache_hits += int(hit)
            except Exception:
                repository.update_source_inspection(
                    source.source_id,
                    status="failed",
                    page_count=None,
                    metadata={},
                    intake_json_path=None,
                )
                raise

        combined_report, page_map = _combined_report(
            project,
            sources,
            reports,
        )
        combined_report.to_json_file(run_paths.combined_report_json)
        run_paths.source_page_map_json.write_text(
            json.dumps(page_map, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        _check_cancel(repository, job_id)

        repository.update_job(
            job_id,
            stage="source_summaries",
            progress=30,
            message="Đang tóm tắt từng nguồn độc lập.",
        )
        effective_key = api_key or settings.api_key
        client = (
            MockStructuredClient()
            if job.mode == "mock"
            else GeminiStructuredClient(
                api_key=effective_key or settings.require_api_key(),
                model=settings.model,
            )
        )

        try:
            synthesis_service = SynthesisService(
                client=client,
                prompt_dir=PROMPT_DIR,
                temperature=settings.temperature,
            )
            quotas = _summary_quotas(len(sources), request.max_chunks)
            summaries: list[ChunkSummary] = []
            chunks_truncated = False
            summary_cache_hits = 0

            for index, (source, report, quota) in enumerate(
                zip(sources, reports, quotas, strict=True),
                start=1,
            ):
                _check_cancel(repository, job_id)
                repository.update_job(
                    job_id,
                    progress=30 + int(30 * index / len(sources)),
                    message=f"Đang tóm tắt nguồn {index}/{len(sources)}.",
                )
                source_summaries, truncated, hit = _load_or_create_summaries(
                    service=synthesis_service,
                    cache=cache,
                    source=source,
                    report=report,
                    request=request,
                    quota=quota,
                    model_name="mock" if job.mode == "mock" else settings.model,
                )
                summaries.extend(source_summaries)
                chunks_truncated = chunks_truncated or truncated or quota == 0
                summary_cache_hits += int(hit)

            if not summaries:
                raise RuntimeError(
                    "No extractable text was found in enabled sources. "
                    "OCR is not included in v0.8."
                )

            _check_cancel(repository, job_id)
            repository.update_job(
                job_id,
                stage="review_synthesis",
                progress=66,
                message="Đang hợp nhất các bản tóm tắt thành ReviewSpec.",
            )
            generated, review_cache_hit = _load_or_create_review(
                service=synthesis_service,
                cache=cache,
                combined_report=combined_report,
                request=request,
                summaries=summaries,
                chunks_truncated=chunks_truncated,
                model_name="mock" if job.mode == "mock" else settings.model,
            )
        finally:
            client.close()

        review_spec: ReviewSpec = generated.to_review_spec()
        run_paths.review_json.write_text(
            review_spec.model_dump_json(indent=2),
            encoding="utf-8",
        )

        _check_cancel(repository, job_id)
        repository.update_job(
            job_id,
            stage="quality_gate",
            progress=78,
            message="Đang chạy Clinical Quality Gate trên nguồn hợp nhất.",
        )
        quality: QualityGateReport = run_quality_gate(
            review_spec,
            combined_report,
            asset_base_dir=project.workspace_path,
            fail_on_warning=job.fail_on_warning,
        )
        run_paths.quality_json.write_text(
            quality.model_dump_json(indent=2),
            encoding="utf-8",
        )

        _check_cancel(repository, job_id)
        repository.update_job(
            job_id,
            stage="docx",
            progress=90,
            message="Đang tạo tài liệu Word.",
        )
        created_path, render_warnings = render_review(
            spec=review_spec,
            output_path=run_paths.output_docx,
            asset_base_dir=project.workspace_path,
        )

        version = project.active_review_version + 1
        versioned_review = (
            Path(project.workspace_path)
            / "artifacts"
            / f"review_spec_v{version:04d}.json"
        )
        versioned_review.write_bytes(run_paths.review_json.read_bytes())

        artifacts = {
            "combined_report": (
                run_paths.combined_report_json,
                "combined_inspection_report.json",
                "application/json",
            ),
            "source_page_map": (
                run_paths.source_page_map_json,
                "source_page_map.json",
                "application/json",
            ),
            "review_spec": (
                run_paths.review_json,
                "review_spec.json",
                "application/json",
            ),
            "quality_report": (
                run_paths.quality_json,
                "quality_gate_report.json",
                "application/json",
            ),
            "docx": (
                Path(created_path),
                "medical_review.docx",
                (
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                ),
            ),
        }
        repository.register_artifacts(job_id, artifacts)
        downloads = {
            name: f"/api/jobs/{job_id}/artifacts/{name}"
            for name in artifacts
        }
        repository.update_job(
            job_id,
            status="completed",
            stage="completed",
            progress=100,
            message=(
                "Hoàn tất pipeline nhiều nguồn."
                + (
                    f" Có {len(render_warnings)} cảnh báo renderer."
                    if render_warnings
                    else ""
                )
            ),
            quality_passed=quality.passed,
            metrics={
                "sources": len(sources),
                "pages": combined_report.metadata.page_count,
                "claims": quality.metrics.total_claims,
                "source_coverage_ratio": quality.metrics.source_coverage_ratio,
                "numeric_support_ratio": quality.metrics.numeric_support_ratio,
                "errors": quality.metrics.error_count,
                "warnings": quality.metrics.warning_count,
                "intake_cache_hits": intake_cache_hits,
                "summary_cache_hits": summary_cache_hits,
                "review_cache_hit": int(review_cache_hit),
            },
            downloads=downloads,
        )
        repository.set_project_status(
            project.project_id,
            "completed",
            active_review_version=version,
        )
    except JobCancelled as exc:
        repository.update_job(
            job_id,
            status="cancelled",
            stage="cancelled",
            progress=100,
            message="Job đã được hủy tại checkpoint an toàn.",
            error=str(exc),
        )
        repository.set_project_status(project.project_id, "draft")
    except Exception as exc:
        repository.update_job(
            job_id,
            status="failed",
            stage="failed",
            progress=100,
            message="Pipeline thất bại.",
            error=str(exc),
        )
        repository.set_project_status(project.project_id, "failed")
