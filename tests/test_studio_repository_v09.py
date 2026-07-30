from pathlib import Path

from schemas.project_schema import ProjectCreate
from schemas.studio_schema import FigureUpdate
from storage.database import Database
from storage.repository import AppRepository
from storage.studio_repository import StudioRepository


def test_review_versions_and_figures_are_persistent(tmp_path):
    database = Database(tmp_path / "app.db")
    database.initialize()
    app_repo = AppRepository(database)
    studio = StudioRepository(database)
    workspace = tmp_path / "project"
    workspace.mkdir()
    project = app_repo.create_project(
        ProjectCreate(title="Review", topic="Shock"),
        workspace,
    )
    source_path = workspace / "source.pdf"
    source_path.write_bytes(b"%PDF-test")
    source = app_repo.add_source(
        project_id=project.project_id,
        original_name="source.pdf",
        stored_name="source.pdf",
        file_path=source_path,
        sha256="a" * 64,
        media_type="application/pdf",
        extension=".pdf",
        source_kind="guideline",
        role="primary",
        size_bytes=9,
    )
    review_path = workspace / "review.json"
    review_path.write_text("{}", encoding="utf-8")
    version = studio.create_review_version(
        project.project_id,
        review_path,
        "Initial",
    )
    image = workspace / "figure.png"
    image.write_bytes(b"png")
    figure = studio.create_figure(
        project_id=project.project_id,
        source_id=source.source_id,
        source_sha256=source.sha256,
        page_number=1,
        clip_norm=[0.1, 0.1, 0.9, 0.9],
        render_dpi=240,
        image_path=image,
        caption="Figure",
        source_note="Source page 1",
        alt_text="Alt",
        interpretation=[],
    )
    updated = studio.update_figure(
        figure.figure_id,
        FigureUpdate(status="selected"),
    )

    assert version.version_number == 1
    assert app_repo.get_project(project.project_id).active_review_version == 1
    assert updated.status == "selected"
    assert studio.list_figures(project.project_id)[0].figure_id == figure.figure_id
