"""Persistent project, source, job, and artifact endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    HTTPException,
    UploadFile,
)
from fastapi.responses import FileResponse

from api.app_context import (
    CACHE_SERVICE,
    CLEANUP_SERVICE,
    PROJECT_SERVICE,
    REPOSITORY,
)
from core.ai_settings import AISettings
from schemas.project_schema import (
    JobCreate,
    JobRecord,
    ProjectCreate,
    ProjectDetail,
    ProjectRecord,
    ProjectUpdate,
    SourceRecord,
    SourceUpdate,
)
from schemas.synthesis_request_schema import SynthesisRequest
from services.multi_source_pipeline import process_project_job
from services.session_secret_service import SESSION_SECRETS


router = APIRouter(prefix="/api", tags=["projects"])


@router.post("/projects", response_model=ProjectRecord, status_code=201)
def create_project(request: ProjectCreate) -> ProjectRecord:
    return PROJECT_SERVICE.create_project(request)


@router.get("/projects", response_model=list[ProjectRecord])
def list_projects() -> list[ProjectRecord]:
    return REPOSITORY.list_projects()


@router.get("/projects/{project_id}", response_model=ProjectDetail)
def get_project(project_id: str) -> ProjectDetail:
    detail = PROJECT_SERVICE.get_detail(project_id)

    if detail is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.")

    return detail


@router.patch("/projects/{project_id}", response_model=ProjectRecord)
def update_project(
    project_id: str,
    request: ProjectUpdate,
) -> ProjectRecord:
    try:
        return PROJECT_SERVICE.update_project(project_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.") from exc


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: str) -> None:
    if not PROJECT_SERVICE.delete_project(project_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy project.")


async def _read_upload(upload: UploadFile) -> bytes:
    chunks: list[bytes] = []
    total_size = 0

    while True:
        chunk = await upload.read(1024 * 1024)

        if not chunk:
            break

        total_size += len(chunk)
        if total_size > 50 * 1024 * 1024:
            raise HTTPException(
                status_code=413,
                detail="Một nguồn không được vượt quá 50 MB.",
            )
        chunks.append(chunk)

    return b"".join(chunks)


@router.post(
    "/projects/{project_id}/sources",
    response_model=SourceRecord,
    status_code=201,
)
async def add_source(
    project_id: str,
    file: Annotated[UploadFile, File(description="PDF/DOCX/PNG/JPEG")],
    role: Annotated[str | None, Form()] = None,
    source_kind: Annotated[str, Form()] = "other",
) -> SourceRecord:
    content = await _read_upload(file)

    try:
        return PROJECT_SERVICE.add_source(
            project_id,
            original_name=file.filename or "source",
            content=content,
            media_type=file.content_type,
            role=role,
            source_kind=source_kind,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch(
    "/projects/{project_id}/sources/{source_id}",
    response_model=SourceRecord,
)
def update_source(
    project_id: str,
    source_id: str,
    request: SourceUpdate,
) -> SourceRecord:
    try:
        return PROJECT_SERVICE.update_source(project_id, source_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy nguồn.") from exc


@router.delete(
    "/projects/{project_id}/sources/{source_id}",
    status_code=204,
)
def delete_source(project_id: str, source_id: str) -> None:
    if not PROJECT_SERVICE.delete_source(project_id, source_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy nguồn.")


def _start_job(
    background_tasks: BackgroundTasks,
    project_id: str,
    request: JobCreate,
) -> JobRecord:
    project = REPOSITORY.get_project(project_id)

    if project is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy project.")

    sources = REPOSITORY.list_sources(project_id, enabled_only=True)

    if not sources:
        raise HTTPException(
            status_code=422,
            detail="Project chưa có nguồn đang bật.",
        )

    settings = AISettings.from_environment()
    api_key: str | None = None

    if request.mode == "live":
        if request.session_id:
            api_key = SESSION_SECRETS.pop(request.session_id)

            if api_key is None:
                raise HTTPException(
                    status_code=422,
                    detail="BYOK session không tồn tại hoặc đã hết hạn.",
                )
        elif settings.api_key:
            api_key = settings.api_key
        else:
            raise HTTPException(
                status_code=422,
                detail="Gemini live cần BYOK session hoặc GEMINI_API_KEY local.",
            )

    job = REPOSITORY.create_job(
        project_id=project_id,
        mode=request.mode,
        fail_on_warning=request.fail_on_warning,
    )
    synthesis_request = SynthesisRequest(
        topic=project.topic,
        audience=project.audience,
        language=project.language,
        detail_level=project.detail_level,
        max_chunk_chars=settings.max_chunk_chars,
        max_chunks=settings.max_chunks,
    )
    background_tasks.add_task(
        process_project_job,
        repository=REPOSITORY,
        cache=CACHE_SERVICE,
        job_id=job.job_id,
        request=synthesis_request,
        settings=settings,
        api_key=api_key,
    )
    return job


@router.post(
    "/projects/{project_id}/jobs",
    response_model=JobRecord,
    status_code=202,
)
def create_job(
    project_id: str,
    request: JobCreate,
    background_tasks: BackgroundTasks,
) -> JobRecord:
    return _start_job(background_tasks, project_id, request)


@router.get("/jobs/{job_id}", response_model=JobRecord)
def get_job(job_id: str) -> JobRecord:
    job = REPOSITORY.get_job(job_id)

    if job is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy job.")

    return job


@router.post("/jobs/{job_id}/cancel", response_model=JobRecord)
def cancel_job(job_id: str) -> JobRecord:
    job = REPOSITORY.get_job(job_id)

    if job is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy job.")

    if job.status not in {"queued", "running"}:
        raise HTTPException(
            status_code=409,
            detail="Chỉ có thể hủy job đang chờ hoặc đang chạy.",
        )

    return REPOSITORY.request_cancel(job_id)


@router.post(
    "/jobs/{job_id}/retry",
    response_model=JobRecord,
    status_code=202,
)
def retry_job(
    job_id: str,
    request: JobCreate,
    background_tasks: BackgroundTasks,
) -> JobRecord:
    previous = REPOSITORY.get_job(job_id)

    if previous is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy job.")

    if previous.status not in {"failed", "cancelled", "interrupted"}:
        raise HTTPException(
            status_code=409,
            detail="Job hiện tại không ở trạng thái có thể retry.",
        )

    return _start_job(background_tasks, previous.project_id, request)


@router.get("/jobs/{job_id}/artifacts/{artifact_name}")
def download_artifact(job_id: str, artifact_name: str) -> FileResponse:
    job = REPOSITORY.get_job(job_id)

    if job is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy job.")

    artifact = REPOSITORY.get_artifact(job_id, artifact_name)

    if artifact is None:
        raise HTTPException(
            status_code=404,
            detail="Artifact chưa sẵn sàng hoặc không tồn tại.",
        )

    path, download_name, media_type = artifact

    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Artifact file đã bị xóa.")

    if artifact_name == "docx":
        REPOSITORY.mark_project_downloaded(job.project_id)

    return FileResponse(
        path=path,
        filename=download_name,
        media_type=media_type,
    )


@router.post("/maintenance/cleanup")
def cleanup_expired_projects() -> dict[str, object]:
    deleted = CLEANUP_SERVICE.cleanup_expired()
    return {"deleted_count": len(deleted), "project_ids": deleted}
