import fitz

from core.ai_settings import AISettings
from schemas.project_schema import ProjectCreate
from schemas.synthesis_request_schema import SynthesisRequest
from services.cache_service import CacheService
from services.multi_source_pipeline import process_project_job
from services.project_service import ProjectService
from storage.database import Database
from storage.repository import AppRepository


def pdf_bytes(text: str) -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), text)
    content = document.tobytes()
    document.close()
    return content


def test_mock_multi_source_pipeline_persists_artifacts_and_cache(tmp_path):
    database = Database(tmp_path / "app.db")
    database.initialize()
    repository = AppRepository(database)
    service = ProjectService(repository, tmp_path / "projects")
    cache = CacheService(tmp_path / "cache", database)
    project = service.create_project(
        ProjectCreate(title="Shock review", topic="Cardiogenic shock")
    )

    for index in range(2):
        service.add_source(
            project.project_id,
            original_name=f"source_{index + 1}.pdf",
            content=pdf_bytes(
                f"Source {index + 1}: norepinephrine and close monitoring in shock."
            ),
            media_type="application/pdf",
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
        max_chunk_chars=2000,
        max_chunks=4,
    )
    request = SynthesisRequest(
        topic="Cardiogenic shock",
        audience="Physicians",
        language="en",
        detail_level="standard",
        max_chunk_chars=2000,
        max_chunks=4,
    )

    process_project_job(
        repository=repository,
        cache=cache,
        job_id=job.job_id,
        request=request,
        settings=settings,
        api_key=None,
    )

    completed = repository.get_job(job.job_id)
    assert completed is not None
    assert completed.status == "completed"
    assert completed.metrics["sources"] == 2
    assert repository.get_artifact(job.job_id, "docx") is not None
    assert repository.get_artifact(job.job_id, "source_page_map") is not None
