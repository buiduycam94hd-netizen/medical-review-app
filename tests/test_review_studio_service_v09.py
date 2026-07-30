from schemas.project_schema import ProjectCreate
from schemas.review_schema import ParagraphBlock, ReviewSpec, SectionSpec
from schemas.studio_schema import ReviewSaveRequest, SectionRewriteRequest
from services.review_studio_service import ReviewStudioService
from storage.database import Database
from storage.repository import AppRepository
from storage.studio_repository import StudioRepository


def test_review_versions_and_mock_rewrite(tmp_path):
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
    review = ReviewSpec(
        title="Shock",
        sections=[
            SectionSpec(
                title="Treatment",
                blocks=[
                    ParagraphBlock(
                        type="paragraph",
                        text="Use 0.05 mcg/kg/min with monitoring.",
                    )
                ],
            )
        ],
        references=["Source"],
    )
    source_path = workspace / "pipeline_review.json"
    source_path.write_text(review.model_dump_json(indent=2), encoding="utf-8")
    job = app_repo.create_job(
        project_id=project.project_id,
        mode="mock",
        fail_on_warning=False,
    )
    app_repo.register_artifacts(
        job.job_id,
        {
            "review_spec": (
                source_path,
                "review_spec.json",
                "application/json",
            )
        },
    )
    service = ReviewStudioService(app_repo, studio_repo)
    initial = service.ensure_initial_version(project.project_id)
    rewritten = service.rewrite_section(
        project.project_id,
        SectionRewriteRequest(
            section_index=0,
            instruction="Rút gọn",
            mode="mock",
        ),
        api_key=None,
    )

    assert initial.version.version_number == 1
    assert rewritten.version.version_number == 2
    assert "0.05" in rewritten.review.sections[0].blocks[0].text
