from io import BytesIO

import fitz
import pytest
from PIL import Image

from schemas.project_schema import ProjectCreate, SourceUpdate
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


def png_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (64, 64), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def build_service(tmp_path):
    database = Database(tmp_path / "app.db")
    database.initialize()
    repository = AppRepository(database)
    service = ProjectService(repository, tmp_path / "projects")
    project = service.create_project(
        ProjectCreate(title="Multi-source", topic="Shock")
    )
    return repository, service, project


def test_add_multiple_sources_and_change_primary(tmp_path):
    repository, service, project = build_service(tmp_path)
    first = service.add_source(
        project.project_id,
        original_name="first.pdf",
        content=pdf_bytes("First source text for cardiogenic shock."),
        media_type="application/pdf",
    )
    second = service.add_source(
        project.project_id,
        original_name="figure.png",
        content=png_bytes(),
        media_type="image/png",
    )

    assert first.role == "primary"
    assert second.role == "supplemental"

    service.update_source(
        project.project_id,
        second.source_id,
        SourceUpdate(role="primary"),
    )
    sources = repository.list_sources(project.project_id)

    assert sum(source.role == "primary" for source in sources) == 1
    assert next(source for source in sources if source.source_id == second.source_id).role == "primary"


def test_duplicate_source_hash_is_rejected(tmp_path):
    _, service, project = build_service(tmp_path)
    content = pdf_bytes("Duplicate source.")
    service.add_source(
        project.project_id,
        original_name="one.pdf",
        content=content,
        media_type="application/pdf",
    )

    with pytest.raises(ValueError, match="already"):
        service.add_source(
            project.project_id,
            original_name="two.pdf",
            content=content,
            media_type="application/pdf",
        )
