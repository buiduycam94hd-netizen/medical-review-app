"""Persistent multi-source hierarchical pipeline for Medical Review App v1.1."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from core.ai_settings import AISettings
from core.language_policy import LANGUAGE_POLICY_VERSION
from renderer.docx_renderer import render_review
from schemas.chapter_synthesis_schema import (
    ChapterDraft,
    ChapterPlan,
    ChunkEvidence,
    GenerationMetrics,
    SourceRegistryItem,
)
from schemas.language_integrity_schema import LanguageRepairAuditLog
from schemas.project_schema import ProjectRecord, SourceRecord
from schemas.quality_gate_schema import QualityGateReport
from schemas.source_document_schema import (
    PDFInspectionReport,
    PDFPageReport,
    SourceDocumentMetadata,
)
from schemas.synthesis_request_schema import SourceChunk, SynthesisRequest
from services.cache_service import CacheService, PROCESSING_VERSION, PROMPT_VERSION
from services.clinical_quality_gate import run_quality_gate
from services.document_chunker import chunk_pdf_report
from services.gemini_client import GeminiStructuredClient, MockStructuredClient
from services.language_repair_service import LanguageRepairService
from services.hierarchical_synthesis_service import (
    HierarchicalSynthesisService,
    build_coverage_report,
    build_source_catalog,
)
from services.source_intake import inspect_source
from storage.repository import AppRepository


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROMPT_DIR = PROJECT_ROOT / "prompts"


class JobCancelled(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ProjectRunPaths:
    root: Path
    chapters_dir: Path
    combined_report_json: Path
    source_page_map_json: Path
    source_structure_json: Path
    chunk_catalog_json: Path
    chapter_plan_json: Path
    evidence_store_json: Path
    coverage_report_json: Path
    review_bundle_json: Path
    generation_metrics_json: Path
    language_integrity_json: Path
    language_repair_audit_json: Path
    review_json: Path
    quality_json: Path
    output_docx: Path


def create_run_paths(project: ProjectRecord, job_id: str) -> ProjectRunPaths:
    root = Path(project.workspace_path) / "runs" / job_id
    root.mkdir(parents=True, exist_ok=False)
    chapters_dir = root / "chapters"
    chapters_dir.mkdir()
    return ProjectRunPaths(
        root=root,
        chapters_dir=chapters_dir,
        combined_report_json=root / "combined_inspection_report.json",
        source_page_map_json=root / "source_page_map.json",
        source_structure_json=root / "source_structure.json",
        chunk_catalog_json=root / "chunk_catalog.json",
        chapter_plan_json=root / "chapter_plan.json",
        evidence_store_json=root / "evidence_store.json",
        coverage_report_json=root / "coverage_report.json",
        review_bundle_json=root / "review_bundle.json",
        generation_metrics_json=root / "generation_metrics.json",
        language_integrity_json=root / "language_integrity_report.json",
        language_repair_audit_json=root / "language_repair_audit.json",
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


def _build_source_registry(
    sources: list[SourceRecord],
    reports: list[PDFInspectionReport],
) -> list[SourceRegistryItem]:
    return [
        SourceRegistryItem(
            source_id=source.source_id,
            source_file=source.original_name,
            source_sha256=source.sha256,
            source_kind=source.source_kind,
            role=source.role,
            title=report.metadata.title,
            author=report.metadata.author,
            organization=source.organization,
            publication_year=source.publication_year,
            page_count=report.metadata.page_count,
            text_page_count=report.text_page_count + report.mixed_page_count,
            text_character_count=report.total_text_character_count,
        )
        for source, report in zip(sources, reports, strict=True)
    ]


def _build_chunks(
    sources: list[SourceRecord],
    reports: list[PDFInspectionReport],
    *,
    max_chunk_chars: int,
) -> tuple[list[SourceChunk], dict[str, SourceRecord]]:
    chunks: list[SourceChunk] = []
    chunk_sources: dict[str, SourceRecord] = {}
    for source, report in zip(sources, reports, strict=True):
        for item in chunk_pdf_report(report, max_chars=max_chunk_chars):
            chunk = item.model_copy(
                update={
                    "chunk_id": f"{source.source_id[:8]}_{item.chunk_id}",
                    "source_file": source.original_name,
                }
            )
            chunks.append(chunk)
            chunk_sources[chunk.chunk_id] = source
    return chunks, chunk_sources


def _chunk_catalog(chunks: list[SourceChunk]) -> list[dict[str, object]]:
    return [
        {
            "chunk_id": item.chunk_id,
            "source_file": item.source_file,
            "page_numbers": item.page_numbers,
            "character_count": item.character_count,
            "text_sha256": hashlib.sha256(item.text.encode("utf-8")).hexdigest(),
        }
        for item in chunks
    ]


def _reference_strings(
    sources: list[SourceRecord],
    reports: list[PDFInspectionReport],
) -> list[str]:
    references: list[str] = []
    for source, report in zip(sources, reports, strict=True):
        creator = source.organization or report.metadata.author or "Không rõ tác giả"
        title = report.metadata.title or Path(source.original_name).stem
        year = str(source.publication_year) if source.publication_year else "không rõ năm"
        references.append(
            f"{creator}. {title}. {year}. Nguồn tệp: {source.original_name}."
        )
    return list(dict.fromkeys(references))


def _json_digest(payload: object) -> str:
    return hashlib.sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def process_project_job(
    *,
    repository: AppRepository,
    cache: CacheService,
    job_id: str,
    request: SynthesisRequest,
    settings: AISettings,
    api_key: str | None,
) -> None:
    """Run a persistent, full-coverage hierarchical project job."""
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

    try:
        sources = repository.list_sources(project.project_id, enabled_only=True)
        if not sources:
            raise RuntimeError("Project has no enabled sources.")

        repository.set_project_status(project.project_id, "processing")
        repository.update_job(
            job_id,
            status="running",
            stage="source_intake",
            progress=3,
            message=f"Đang kiểm tra {len(sources)} nguồn.",
        )
        run_paths = create_run_paths(project, job_id)
        reports: list[PDFInspectionReport] = []
        intake_cache_hits = 0

        for index, source in enumerate(sources, start=1):
            _check_cancel(repository, job_id)
            repository.update_job(
                job_id,
                progress=3 + int(17 * index / len(sources)),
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

        combined_report, page_map = _combined_report(project, sources, reports)
        combined_report.to_json_file(run_paths.combined_report_json)
        run_paths.source_page_map_json.write_text(
            json.dumps(page_map, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        registry = _build_source_registry(sources, reports)
        run_paths.source_structure_json.write_text(
            json.dumps(
                [item.model_dump(mode="json") for item in registry],
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        chunks, chunk_sources = _build_chunks(
            sources,
            reports,
            max_chunk_chars=request.max_chunk_chars,
        )
        run_paths.chunk_catalog_json.write_text(
            json.dumps(_chunk_catalog(chunks), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        if not chunks:
            raise RuntimeError(
                "Không tìm thấy lớp văn bản có thể tổng hợp. OCR chưa nằm trong v1.1."
            )
        if len(chunks) > request.max_chunks:
            raise RuntimeError(
                "Tài liệu tạo ra "
                f"{len(chunks)} chunk, vượt ngưỡng an toàn {request.max_chunks}. "
                "Pipeline v1.1 không cắt âm thầm. Hãy tăng MAX_TOTAL_CHUNKS "
                "sau khi đánh giá RPM/chi phí hoặc chia project thành bộ nguồn nhỏ hơn."
            )

        _check_cancel(repository, job_id)
        repository.update_job(
            job_id,
            stage="chapter_planning",
            progress=23,
            message=(
                f"Đã lập danh mục toàn bộ {len(chunks)} chunk; đang tạo dàn ý chương."
            ),
        )
        effective_key = api_key or settings.api_key
        client = (
            MockStructuredClient()
            if job.mode == "mock"
            else GeminiStructuredClient(
                api_key=effective_key or settings.require_api_key(),
                model=settings.model,
                max_output_tokens=settings.max_output_tokens,
                max_retries=settings.max_retries,
                retry_base_seconds=settings.retry_base_seconds,
                request_interval_seconds=settings.request_interval_seconds,
            )
        )
        model_name = "mock" if job.mode == "mock" else settings.model
        plan_cache_hit = False
        evidence_cache_hits = 0
        chapter_cache_hits = 0
        chunk_results: list[ChunkEvidence] = []
        evidence_units = []
        chapters: list[ChapterDraft] = []
        processed_chunks: list[SourceChunk] = []
        pipeline_warnings: list[str] = []
        language_audits = []
        language_stage_reports = []

        try:
            service = HierarchicalSynthesisService(
                client=client,
                prompt_dir=PROMPT_DIR,
                temperature=settings.temperature,
            )
            language_service = LanguageRepairService(
                client=client,
                prompt_dir=PROMPT_DIR,
                model_name=model_name,
            )
            source_catalog = build_source_catalog(
                registry=registry,
                chunks=chunks,
            )
            plan_key = cache.build_key(
                "chapter_plan",
                {
                    "source_hashes": [item.source_sha256 for item in registry],
                    "topic": request.topic,
                    "audience": request.audience,
                    "language": request.language,
                    "detail_level": request.detail_level,
                    "model": model_name,
                    "prompt_version": PROMPT_VERSION,
                    "processing_version": PROCESSING_VERSION,
                    "language_policy_version": LANGUAGE_POLICY_VERSION,
                    "catalog_digest": _json_digest(source_catalog),
                },
            )
            cached_plan = cache.load_json("chapter_plan", plan_key)
            if cached_plan is None:
                plan = service.create_chapter_plan(
                    request=request,
                    source_catalog=source_catalog,
                )
            else:
                plan = ChapterPlan.model_validate(cached_plan)
                plan_cache_hit = True
            plan, plan_language_report, plan_audits = (
                language_service.validate_and_repair_plan(
                    plan,
                    language=request.language,
                )
            )
            language_stage_reports.append(plan_language_report)
            language_audits.extend(plan_audits)
            cache.save_json(
                "chapter_plan",
                plan_key,
                plan.model_dump(mode="json"),
            )
            run_paths.chapter_plan_json.write_text(
                plan.model_dump_json(indent=2),
                encoding="utf-8",
            )
            plan_digest = _json_digest(plan.model_dump(mode="json"))

            for index, chunk in enumerate(chunks, start=1):
                _check_cancel(repository, job_id)
                repository.update_job(
                    job_id,
                    stage="evidence_extraction",
                    progress=27 + int(35 * index / len(chunks)),
                    message=(
                        f"Đang trích bằng chứng từ chunk {index}/{len(chunks)}; "
                        "không bỏ qua phần cuối tài liệu."
                    ),
                )
                source = chunk_sources[chunk.chunk_id]
                evidence_key = cache.build_key(
                    "chapter_evidence",
                    {
                        "source_sha256": source.sha256,
                        "chunk_id": chunk.chunk_id,
                        "chunk_text_sha256": hashlib.sha256(
                            chunk.text.encode("utf-8")
                        ).hexdigest(),
                        "plan_digest": plan_digest,
                        "topic": request.topic,
                        "model": model_name,
                        "prompt_version": PROMPT_VERSION,
                        "processing_version": PROCESSING_VERSION,
                        "language_policy_version": LANGUAGE_POLICY_VERSION,
                    },
                )
                cached = cache.load_json("chapter_evidence", evidence_key)
                if cached is None:
                    chunk_result = service.extract_chunk_evidence(
                        request=request,
                        chunk=chunk,
                        plan=plan,
                    )
                    cache.save_json(
                        "chapter_evidence",
                        evidence_key,
                        chunk_result.model_dump(mode="json"),
                    )
                else:
                    chunk_result = ChunkEvidence.model_validate(cached)
                    evidence_cache_hits += 1
                chunk_results.append(chunk_result)
                processed_chunks.append(chunk)
                evidence_units.extend(
                    service.materialize_evidence_units(
                        chunk_result=chunk_result,
                        source_id=source.source_id,
                    )
                )
                pipeline_warnings.extend(chunk_result.limitations)

            run_paths.evidence_store_json.write_text(
                json.dumps(
                    [item.model_dump(mode="json") for item in evidence_units],
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            if not evidence_units:
                raise RuntimeError(
                    "Không trích được EvidenceUnit liên quan từ các nguồn. "
                    "Hãy kiểm tra chủ đề, lớp văn bản và tài liệu đầu vào."
                )

            for index, chapter in enumerate(plan.chapters, start=1):
                _check_cancel(repository, job_id)
                repository.update_job(
                    job_id,
                    stage="chapter_synthesis",
                    progress=63 + int(17 * index / len(plan.chapters)),
                    message=f"Đang viết chương {index}/{len(plan.chapters)}: {chapter.title}",
                )
                chapter_evidence = [
                    item for item in evidence_units
                    if chapter.chapter_id in item.target_chapter_ids
                ]
                chapter_key = cache.build_key(
                    "chapter_draft",
                    {
                        "chapter": chapter.model_dump(mode="json"),
                        "evidence_digest": _json_digest(
                            [item.model_dump(mode="json") for item in chapter_evidence]
                        ),
                        "topic": request.topic,
                        "audience": request.audience,
                        "language": request.language,
                        "detail_level": request.detail_level,
                        "model": model_name,
                        "prompt_version": PROMPT_VERSION,
                        "processing_version": PROCESSING_VERSION,
                        "language_policy_version": LANGUAGE_POLICY_VERSION,
                    },
                )
                cached = cache.load_json("chapter_draft", chapter_key)
                if cached is None:
                    draft = service.synthesize_chapter(
                        request=request,
                        chapter=chapter,
                        evidence_units=chapter_evidence,
                    )
                else:
                    draft = ChapterDraft.model_validate(cached)
                    chapter_cache_hits += 1
                draft, chapter_language_report, chapter_audits = (
                    language_service.validate_and_repair_chapter(
                        draft,
                        language=request.language,
                    )
                )
                language_stage_reports.append(chapter_language_report)
                language_audits.extend(chapter_audits)
                cache.save_json(
                    "chapter_draft",
                    chapter_key,
                    draft.model_dump(mode="json"),
                )
                chapters.append(draft)
                (run_paths.chapters_dir / f"{chapter.chapter_id}.json").write_text(
                    draft.model_dump_json(indent=2),
                    encoding="utf-8",
                )

            coverage_warnings = []
            if combined_report.scanned_page_count:
                coverage_warnings.append(
                    f"Có {combined_report.scanned_page_count} trang scan chưa OCR."
                )
            coverage = build_coverage_report(
                source_registry=registry,
                chunks=chunks,
                processed_chunks=processed_chunks,
                evidence_units=evidence_units,
                chapters_planned=len(plan.chapters),
                chapters_completed=len(chapters),
                warnings=coverage_warnings,
            )
            run_paths.coverage_report_json.write_text(
                coverage.model_dump_json(indent=2),
                encoding="utf-8",
            )
            bundle = service.assemble_review_bundle(
                request=request,
                source_registry=registry,
                plan=plan,
                evidence_units=evidence_units,
                chapters=chapters,
                coverage=coverage,
                references=_reference_strings(sources, reports),
                warnings=pipeline_warnings + coverage_warnings,
            )
            review_spec, language_report, final_audits = (
                language_service.validate_and_repair_review_spec(
                    bundle.review_spec,
                    language=request.language,
                )
            )
            language_audits.extend(final_audits)
            language_report = language_report.model_copy(
                update={
                    "repaired_fields": sum(
                        item.status == "PASSED" for item in language_audits
                    )
                }
            )
            bundle = bundle.model_copy(
                update={
                    "review_spec": review_spec,
                    "language_integrity": language_report,
                }
            )
            run_paths.language_integrity_json.write_text(
                language_report.model_dump_json(indent=2),
                encoding="utf-8",
            )
            run_paths.language_repair_audit_json.write_text(
                LanguageRepairAuditLog(
                    policy_version=LANGUAGE_POLICY_VERSION,
                    repairs=language_audits,
                ).model_dump_json(indent=2),
                encoding="utf-8",
            )
            run_paths.review_bundle_json.write_text(
                bundle.model_dump_json(indent=2),
                encoding="utf-8",
            )
            run_paths.review_json.write_text(
                review_spec.model_dump_json(indent=2),
                encoding="utf-8",
            )
        finally:
            partial_metrics = GenerationMetrics(
                model=model_name,
                mode=job.mode,
                calls=client.get_call_metrics(),
            )
            run_paths.generation_metrics_json.write_text(
                partial_metrics.model_dump_json(indent=2),
                encoding="utf-8",
            )
            client.close()

        _check_cancel(repository, job_id)
        repository.update_job(
            job_id,
            stage="quality_gate",
            progress=83,
            message="Đang chạy Clinical Quality Gate trên bản ghép theo chương.",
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
            progress=92,
            message="Đang tạo DOCX từ các chương đã hoàn tất.",
        )
        created_path, render_warnings = render_review(
            spec=review_spec,
            output_path=run_paths.output_docx,
            asset_base_dir=project.workspace_path,
            language_report=language_report,
            strict_language=True,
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
            "source_structure": (
                run_paths.source_structure_json,
                "source_structure.json",
                "application/json",
            ),
            "chunk_catalog": (
                run_paths.chunk_catalog_json,
                "chunk_catalog.json",
                "application/json",
            ),
            "chapter_plan": (
                run_paths.chapter_plan_json,
                "chapter_plan.json",
                "application/json",
            ),
            "evidence_store": (
                run_paths.evidence_store_json,
                "evidence_store.json",
                "application/json",
            ),
            "coverage_report": (
                run_paths.coverage_report_json,
                "coverage_report.json",
                "application/json",
            ),
            "review_bundle": (
                run_paths.review_bundle_json,
                "review_bundle.json",
                "application/json",
            ),
            "generation_metrics": (
                run_paths.generation_metrics_json,
                "generation_metrics.json",
                "application/json",
            ),
            "language_integrity": (
                run_paths.language_integrity_json,
                "language_integrity_report.json",
                "application/json",
            ),
            "language_repair_audit": (
                run_paths.language_repair_audit_json,
                "language_repair_audit.json",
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
        coverage = bundle.coverage
        generation_metrics = GenerationMetrics.model_validate_json(
            run_paths.generation_metrics_json.read_text(encoding="utf-8")
        )
        repository.update_job(
            job_id,
            status="completed",
            stage="completed",
            progress=100,
            message=(
                "Hoàn tất pipeline tổng hợp theo chương với độ phủ chunk "
                f"{coverage.processed_chunks}/{coverage.total_chunks}; "
                "Language Integrity Gate đạt."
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
                "chunks_total": coverage.total_chunks,
                "chunks_processed": coverage.processed_chunks,
                "chunk_coverage_ratio": coverage.chunk_coverage_ratio,
                "evidence_chunk_ratio": coverage.evidence_chunk_ratio,
                "evidence_units": coverage.evidence_units,
                "chapters_planned": coverage.chapters_planned,
                "chapters_completed": coverage.chapters_completed,
                "claims": quality.metrics.total_claims,
                "source_coverage_ratio": quality.metrics.source_coverage_ratio,
                "numeric_support_ratio": quality.metrics.numeric_support_ratio,
                "errors": quality.metrics.error_count,
                "warnings": quality.metrics.warning_count,
                "intake_cache_hits": intake_cache_hits,
                "plan_cache_hit": int(plan_cache_hit),
                "evidence_cache_hits": evidence_cache_hits,
                "chapter_cache_hits": chapter_cache_hits,
                "language_fields_checked": language_report.checked_fields,
                "language_fields_repaired": language_report.repaired_fields,
                "language_fields_failed": language_report.failed_fields,
                "language_integrity_passed": int(
                    language_report.status == "PASSED"
                ),
                "ai_calls": generation_metrics.total_calls,
                **(
                    {"input_tokens": generation_metrics.total_input_tokens}
                    if generation_metrics.total_input_tokens is not None
                    else {}
                ),
                **(
                    {"output_tokens": generation_metrics.total_output_tokens}
                    if generation_metrics.total_output_tokens is not None
                    else {}
                ),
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
            message="Pipeline v1.1 RC3 thất bại.",
            error=str(exc),
        )
        repository.set_project_status(project.project_id, "failed")
