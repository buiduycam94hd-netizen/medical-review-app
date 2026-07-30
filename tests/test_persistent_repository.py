from pathlib import Path

from schemas.project_schema import ProjectCreate
from storage.database import Database
from storage.repository import AppRepository


def test_project_persists_across_repository_instances(tmp_path):
    database = Database(tmp_path / "app.db")
    database.initialize()
    repository = AppRepository(database)
    project = repository.create_project(
        ProjectCreate(title="Persistent project", topic="Shock"),
        tmp_path / "workspace",
    )

    reopened = AppRepository(Database(tmp_path / "app.db"))
    loaded = reopened.get_project(project.project_id)

    assert loaded is not None
    assert loaded.title == "Persistent project"


def test_active_jobs_are_marked_interrupted(tmp_path):
    database = Database(tmp_path / "app.db")
    database.initialize()
    repository = AppRepository(database)
    project = repository.create_project(
        ProjectCreate(title="Project", topic="Shock"),
        tmp_path / "workspace",
    )
    job = repository.create_job(
        project_id=project.project_id,
        mode="mock",
        fail_on_warning=False,
    )

    changed = database.mark_active_jobs_interrupted()
    interrupted = repository.get_job(job.job_id)

    assert changed == 1
    assert interrupted is not None
    assert interrupted.status == "interrupted"
