"""Background worker for the local FastAPI/PWA pipeline."""

from __future__ import annotations

from api.job_store import JOB_STORE
from core.ai_settings import AISettings
from schemas.synthesis_request_schema import SynthesisRequest
from services.local_pipeline import (
    LocalRunPaths,
    run_docx_stage,
    run_pdf_stage,
    run_quality_stage,
    run_synthesis_stage,
)


def _download_links(job_id: str) -> dict[str, str]:
    base = f"/api/jobs/{job_id}/artifacts"
    return {
        "inspection_report": f"{base}/inspection_report",
        "review_spec": f"{base}/review_spec",
        "quality_report": f"{base}/quality_report",
        "docx": f"{base}/docx",
    }


def process_job(
    job_id: str,
    paths: LocalRunPaths,
    request: SynthesisRequest,
    settings: AISettings,
    use_mock: bool,
    fail_on_warning: bool,
) -> None:
    try:
        JOB_STORE.update(
            job_id,
            status="running",
            stage="pdf_intake",
            progress=8,
            message="Đang phân tích PDF và tạo preview.",
        )
        source_report = run_pdf_stage(paths)

        JOB_STORE.update(
            job_id,
            stage="structured_synthesis",
            progress=30,
            message=(
                "Đang tạo nội dung có cấu trúc bằng mock."
                if use_mock
                else "Đang gọi Gemini để tổng hợp nội dung có cấu trúc."
            ),
        )
        synthesis = run_synthesis_stage(
            paths,
            source_report,
            request,
            settings,
            use_mock=use_mock,
        )

        JOB_STORE.update(
            job_id,
            stage="quality_gate",
            progress=72,
            message="Đang chạy Clinical Quality Gate.",
        )
        quality = run_quality_stage(
            paths,
            synthesis.review_spec,
            source_report,
            fail_on_warning=fail_on_warning,
        )

        JOB_STORE.update(
            job_id,
            stage="docx",
            progress=88,
            message="Đang tạo tài liệu Word.",
        )
        docx_path, render_warnings = run_docx_stage(
            paths,
            synthesis.review_spec,
        )

        JOB_STORE.set_artifacts(
            job_id,
            {
                "inspection_report": paths.intake_json,
                "review_spec": paths.review_json,
                "quality_report": paths.quality_json,
                "docx": docx_path,
            },
        )

        warnings = list(synthesis.warnings) + list(render_warnings)
        message = "Hoàn tất pipeline."
        if warnings:
            message += f" Có {len(warnings)} cảnh báo kỹ thuật."

        JOB_STORE.update(
            job_id,
            status="completed",
            stage="completed",
            progress=100,
            message=message,
            quality_passed=quality.passed,
            metrics={
                "pages": source_report.metadata.page_count,
                "claims": quality.metrics.total_claims,
                "source_coverage_ratio": quality.metrics.source_coverage_ratio,
                "numeric_support_ratio": quality.metrics.numeric_support_ratio,
                "errors": quality.metrics.error_count,
                "warnings": quality.metrics.warning_count,
            },
            downloads=_download_links(job_id),
        )
    except Exception as exc:
        JOB_STORE.update(
            job_id,
            status="failed",
            stage="failed",
            progress=100,
            message="Pipeline thất bại.",
            error=str(exc),
        )
