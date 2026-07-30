import fitz

from schemas.project_schema import ProjectCreate
from schemas.studio_schema import FigureCropCreate
from services.figure_studio_service import FigureStudioService
from storage.database import Database
from storage.repository import AppRepository
from storage.studio_repository import StudioRepository


def pdf_bytes() -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Figure 1. Cardiogenic shock algorithm")
    content = document.tobytes()
    document.close()
    return content


def test_normalized_crop_is_persisted_and_rendered(tmp_path):
    database = Database(tmp_path / "app.db")
    database.initialize()
    app_repo = AppRepository(database)
    studio_repo = StudioRepository(database)
    workspace = tmp_path / "project"
    workspace.mkdir()
    project = app_repo.create_project(
        ProjectCreate(title="Review", topic="Shock"),
        workspace,
    )
    source_path = workspace / "source.pdf"
    source_path.write_bytes(pdf_bytes())
    source = app_repo.add_source(
        project_id=project.project_id,
        original_name="source.pdf",
        stored_name="source.pdf",
        file_path=source_path,
        sha256="b" * 64,
        media_type="application/pdf",
        extension=".pdf",
        source_kind="guideline",
        role="primary",
        size_bytes=source_path.stat().st_size,
    )
    service = FigureStudioService(app_repo, studio_repo)
    view = service.create_crop(
        project.project_id,
        FigureCropCreate(
            source_id=source.source_id,
            page_number=1,
            clip_norm=[0.05, 0.05, 0.95, 0.30],
            caption="Algorithm",
            source_note="Source: source.pdf, page 1.",
        ),
    )

    assert view.figure.clip_norm == [0.05, 0.05, 0.95, 0.30]
    assert view.figure.render_dpi == 240
    assert service.figure_image_path(
        project.project_id,
        view.figure.figure_id,
    ).exists()
