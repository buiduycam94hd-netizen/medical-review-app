"""Human Review Studio API routes for v0.9."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from api.app_context import (
    FIGURE_STUDIO_SERVICE,
    REPOSITORY,
    REVIEW_STUDIO_SERVICE,
    STUDIO_REPOSITORY,
)
from core.ai_settings import AISettings
from schemas.studio_schema import (
    ClaimProvenanceRecord,
    ClaimProvenanceUpdate,
    ExportRequest,
    ExportResult,
    FigureCandidateSelect,
    FigureCropCreate,
    FigureInsertRequest,
    FigureScanResult,
    FigureUpdate,
    FigureView,
    PreflightReport,
    PreflightRequest,
    ReviewActivateRequest,
    ReviewSaveRequest,
    ReviewSnapshot,
    ReviewVersionRecord,
    SectionApprovalRecord,
    SectionApprovalUpdate,
    SectionRewriteRequest,
)
from services.docx_preflight import render_and_verify_docx, run_docx_preflight
from services.session_secret_service import SESSION_SECRETS


router = APIRouter(prefix="/api", tags=["human-review-studio"])


@router.get(
    "/projects/{project_id}/studio/review",
    response_model=ReviewSnapshot,
)
def get_review(project_id: str) -> ReviewSnapshot:
    try:
        return REVIEW_STUDIO_SERVICE.ensure_initial_version(project_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.put(
    "/projects/{project_id}/studio/review",
    response_model=ReviewSnapshot,
)
def save_review(project_id: str, request: ReviewSaveRequest) -> ReviewSnapshot:
    try:
        return REVIEW_STUDIO_SERVICE.save_review(
            project_id,
            request.review,
            request.change_summary,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.") from exc


@router.get(
    "/projects/{project_id}/studio/review/versions",
    response_model=list[ReviewVersionRecord],
)
def list_review_versions(project_id: str) -> list[ReviewVersionRecord]:
    if REPOSITORY.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.")
    return STUDIO_REPOSITORY.list_review_versions(project_id)


@router.post(
    "/projects/{project_id}/studio/review/activate",
    response_model=ReviewSnapshot,
)
def activate_review(
    project_id: str,
    request: ReviewActivateRequest,
) -> ReviewSnapshot:
    try:
        return REVIEW_STUDIO_SERVICE.activate_version(
            project_id,
            request.version_number,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên bản.") from exc


@router.post(
    "/projects/{project_id}/studio/review/rewrite",
    response_model=ReviewSnapshot,
)
def rewrite_section(
    project_id: str,
    request: SectionRewriteRequest,
) -> ReviewSnapshot:
    api_key = None
    if request.mode == "live":
        if request.session_id:
            api_key = SESSION_SECRETS.pop(request.session_id)
        else:
            api_key = AISettings.from_environment().api_key
        if not api_key:
            raise HTTPException(
                status_code=422,
                detail="Gemini live rewrite cần BYOK session hoặc API key local.",
            )
    try:
        return REVIEW_STUDIO_SERVICE.rewrite_section(
            project_id,
            request,
            api_key=api_key,
        )
    except (ValueError, IndexError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.") from exc


@router.post(
    "/projects/{project_id}/studio/review/normalize-references",
    response_model=ReviewSnapshot,
)
def normalize_references(project_id: str) -> ReviewSnapshot:
    try:
        return REVIEW_STUDIO_SERVICE.normalize_references(project_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.") from exc


@router.post(
    "/projects/{project_id}/sources/{source_id}/studio/scan",
    response_model=FigureScanResult,
)
def scan_figures(project_id: str, source_id: str) -> FigureScanResult:
    try:
        return FIGURE_STUDIO_SERVICE.scan_source(project_id, source_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy nguồn PDF.") from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get(
    "/projects/{project_id}/sources/{source_id}/studio/pages/{page_number}"
)
def get_page_preview(project_id: str, source_id: str, page_number: int) -> FileResponse:
    try:
        path = FIGURE_STUDIO_SERVICE.page_preview_path(
            project_id,
            source_id,
            page_number,
        )
    except (KeyError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy trang.") from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return FileResponse(path, media_type="image/png")


@router.get(
    "/projects/{project_id}/sources/{source_id}/studio/candidates/{candidate_id}"
)
def get_candidate_image(
    project_id: str,
    source_id: str,
    candidate_id: str,
) -> FileResponse:
    try:
        path = FIGURE_STUDIO_SERVICE.candidate_image_path(
            project_id,
            source_id,
            candidate_id,
        )
    except (KeyError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy candidate.") from exc
    return FileResponse(path, media_type="image/png")


@router.post(
    "/projects/{project_id}/studio/figures",
    response_model=FigureView,
    status_code=201,
)
def create_crop(project_id: str, request: FigureCropCreate) -> FigureView:
    try:
        return FIGURE_STUDIO_SERVICE.create_crop(project_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy nguồn PDF.") from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post(
    "/projects/{project_id}/studio/figures/select-candidate",
    response_model=FigureView,
    status_code=201,
)
def select_candidate(
    project_id: str,
    request: FigureCandidateSelect,
) -> FigureView:
    try:
        return FIGURE_STUDIO_SERVICE.select_candidate(project_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy candidate.") from exc


@router.get(
    "/projects/{project_id}/studio/figures",
    response_model=list[FigureView],
)
def list_figures(project_id: str) -> list[FigureView]:
    try:
        return FIGURE_STUDIO_SERVICE.list_figures(project_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.") from exc


@router.patch(
    "/projects/{project_id}/studio/figures/{figure_id}",
    response_model=FigureView,
)
def update_figure(
    project_id: str,
    figure_id: str,
    request: FigureUpdate,
) -> FigureView:
    record = STUDIO_REPOSITORY.get_figure(figure_id)
    if record is None or record.project_id != project_id:
        raise HTTPException(status_code=404, detail="Không tìm thấy figure.")
    try:
        updated = STUDIO_REPOSITORY.update_figure(figure_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy figure.") from exc
    return FIGURE_STUDIO_SERVICE.to_view(updated)


@router.delete(
    "/projects/{project_id}/studio/figures/{figure_id}",
    status_code=204,
)
def delete_figure(project_id: str, figure_id: str) -> None:
    if not FIGURE_STUDIO_SERVICE.delete_figure(project_id, figure_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy figure.")


@router.get(
    "/projects/{project_id}/studio/figures/{figure_id}/image"
)
def get_figure_image(project_id: str, figure_id: str) -> FileResponse:
    try:
        path = FIGURE_STUDIO_SERVICE.figure_image_path(project_id, figure_id)
    except (KeyError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh.") from exc
    return FileResponse(path, media_type="image/png")


@router.post(
    "/projects/{project_id}/studio/figures/{figure_id}/insert",
    response_model=ReviewSnapshot,
)
def insert_figure(
    project_id: str,
    figure_id: str,
    request: FigureInsertRequest,
) -> ReviewSnapshot:
    try:
        return REVIEW_STUDIO_SERVICE.insert_figure(project_id, figure_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy figure/project.") from exc
    except (ValueError, IndexError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get(
    "/projects/{project_id}/studio/provenance",
    response_model=list[ClaimProvenanceRecord],
)
def list_provenance(project_id: str) -> list[ClaimProvenanceRecord]:
    try:
        return REVIEW_STUDIO_SERVICE.refresh_provenance(project_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.") from exc


@router.patch(
    "/projects/{project_id}/studio/provenance/{claim_id}",
    response_model=ClaimProvenanceRecord,
)
def update_provenance(
    project_id: str,
    claim_id: str,
    request: ClaimProvenanceUpdate,
) -> ClaimProvenanceRecord:
    try:
        return STUDIO_REPOSITORY.update_provenance(
            project_id,
            claim_id,
            status=request.status,
            reviewer_note=request.reviewer_note,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy claim.") from exc


@router.get(
    "/projects/{project_id}/studio/approvals",
    response_model=list[SectionApprovalRecord],
)
def list_approvals(project_id: str) -> list[SectionApprovalRecord]:
    if REPOSITORY.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.")
    return STUDIO_REPOSITORY.list_section_approvals(project_id)


@router.put(
    "/projects/{project_id}/studio/approvals",
    response_model=SectionApprovalRecord,
)
def update_approval(
    project_id: str,
    request: SectionApprovalUpdate,
) -> SectionApprovalRecord:
    if REPOSITORY.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.")
    return STUDIO_REPOSITORY.upsert_section_approval(
        SectionApprovalRecord(
            project_id=project_id,
            **request.model_dump(),
        )
    )


def _preflight(project_id: str, strict: bool):
    snapshot = REVIEW_STUDIO_SERVICE.ensure_initial_version(project_id)
    project = REPOSITORY.get_project(project_id)
    assert project is not None
    provenance = REVIEW_STUDIO_SERVICE.refresh_provenance(
        project_id,
        snapshot.review,
    )
    approvals = STUDIO_REPOSITORY.list_section_approvals(project_id)
    report = run_docx_preflight(
        snapshot.review,
        review_version=snapshot.version.version_number,
        asset_base_dir=project.workspace_path,
        provenance=provenance,
        approvals=approvals,
        strict=strict,
    )
    return project, snapshot, report


@router.post(
    "/projects/{project_id}/studio/preflight",
    response_model=PreflightReport,
)
def preflight(project_id: str, request: PreflightRequest) -> PreflightReport:
    try:
        _, _, report = _preflight(project_id, request.strict)
        return report
    except (KeyError, FileNotFoundError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post(
    "/projects/{project_id}/studio/export",
    response_model=ExportResult,
)
def export_review(project_id: str, request: ExportRequest) -> ExportResult:
    try:
        project, snapshot, report = _preflight(project_id, request.strict)
    except (KeyError, FileNotFoundError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    if not report.passed and not request.allow_draft:
        return ExportResult(preflight=report)

    output_dir = Path(project.workspace_path) / "studio" / "exports"
    output_name = f"medical_review_v{snapshot.version.version_number:04d}.docx"
    output_path = output_dir / output_name
    created, warnings, verification = render_and_verify_docx(
        snapshot.review,
        output_path=output_path,
        asset_base_dir=project.workspace_path,
    )
    metadata_path = output_dir / f"preflight_v{snapshot.version.version_number:04d}.json"
    metadata_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return ExportResult(
        preflight=report,
        download_url=f"/api/projects/{project_id}/studio/export/{created.name}",
        output_name=created.name,
        renderer_warnings=warnings,
        verification=verification,
    )


@router.get("/projects/{project_id}/studio/export/{filename}")
def download_studio_export(project_id: str, filename: str) -> FileResponse:
    project = REPOSITORY.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.")
    safe_name = Path(filename).name
    if safe_name != filename or not safe_name.endswith(".docx"):
        raise HTTPException(status_code=400, detail="Tên artifact không hợp lệ.")
    path = Path(project.workspace_path) / "studio" / "exports" / safe_name
    if not path.exists():
        raise HTTPException(status_code=404, detail="DOCX chưa tồn tại.")
    return FileResponse(
        path,
        filename=safe_name,
        media_type=(
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        ),
    )
