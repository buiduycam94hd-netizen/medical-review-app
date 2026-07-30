"""FastAPI backend and static PWA host for Medical Review App v0.7."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api.job_store import JOB_STORE, JobSnapshot
from api.pipeline_worker import process_job
from core.ai_settings import AISettings
from schemas.synthesis_request_schema import SynthesisRequest
from services.local_pipeline import create_local_run

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_ROOT = PROJECT_ROOT / "workspace"
PWA_DIR = PROJECT_ROOT / "web_pwa"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024

app = FastAPI(
    title="Medical Review App API",
    version="0.7.0",
    description=(
        "Local-first API for PDF intake, structured synthesis, "
        "quality checks, and DOCX rendering."
    ),
)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


async def read_upload_limited(upload: UploadFile) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        size += len(chunk)
        if size > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="PDF vượt quá giới hạn 50 MB.")
        chunks.append(chunk)
    return b"".join(chunks)


@app.get("/api/health")
def health() -> dict[str, object]:
    settings = AISettings.from_environment()
    return {
        "status": "ok",
        "version": "0.7.0",
        "default_model": settings.model,
        "mock_default": settings.mock_ai,
        "max_upload_mb": MAX_UPLOAD_BYTES // 1024 // 1024,
    }


@app.post("/api/jobs", response_model=JobSnapshot, status_code=202)
async def create_job(
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File(description="PDF nguồn")],
    topic: Annotated[str, Form(min_length=2)],
    audience: Annotated[str, Form()] = "Bác sĩ và nhân viên y tế",
    detail_level: Annotated[str, Form()] = "chuyên sâu",
    mode: Annotated[str, Form()] = "mock",
    confirm_no_phi: Annotated[bool, Form()] = False,
    fail_on_warning: Annotated[bool, Form()] = False,
) -> JobSnapshot:
    if mode not in {"mock", "live"}:
        raise HTTPException(status_code=422, detail="mode phải là mock hoặc live.")

    filename = file.filename or "source.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Chỉ chấp nhận file PDF.")

    if mode == "live" and not confirm_no_phi:
        raise HTTPException(
            status_code=422,
            detail=(
                "Phải xác nhận PDF không chứa thông tin định danh người bệnh "
                "trước khi gọi Gemini live."
            ),
        )

    content = await read_upload_limited(file)
    settings = AISettings.from_environment()
    if mode == "live":
        settings.require_api_key()

    try:
        paths = create_local_run(WORKSPACE_ROOT, filename, content)
        request = SynthesisRequest(
            topic=topic.strip(),
            audience=audience.strip(),
            language="vi",
            detail_level=detail_level,
            max_chunk_chars=settings.max_chunk_chars,
            max_chunks=settings.max_chunks,
        )
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    snapshot = JOB_STORE.create()
    background_tasks.add_task(
        process_job,
        snapshot.job_id,
        paths,
        request,
        settings,
        mode == "mock",
        fail_on_warning,
    )
    return snapshot


@app.get("/api/jobs/{job_id}", response_model=JobSnapshot)
def get_job(job_id: str) -> JobSnapshot:
    snapshot = JOB_STORE.get(job_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy job.")
    return snapshot


_ARTIFACT_META = {
    "inspection_report": ("inspection_report.json", "application/json"),
    "review_spec": ("review_spec.json", "application/json"),
    "quality_report": ("quality_gate_report.json", "application/json"),
    "docx": (
        "medical_review.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
}


@app.get("/api/jobs/{job_id}/artifacts/{artifact_name}")
def download_artifact(job_id: str, artifact_name: str) -> FileResponse:
    metadata = _ARTIFACT_META.get(artifact_name)
    if metadata is None:
        raise HTTPException(status_code=404, detail="Artifact không hợp lệ.")

    path = JOB_STORE.artifact_path(job_id, artifact_name)
    if path is None or not path.exists() or not path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Artifact chưa sẵn sàng hoặc không tồn tại.",
        )

    filename, media_type = metadata
    return FileResponse(path=path, filename=filename, media_type=media_type)


app.mount("/", StaticFiles(directory=PWA_DIR, html=True), name="pwa")
