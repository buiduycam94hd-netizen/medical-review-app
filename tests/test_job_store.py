"""Tests for local PWA job state."""

from api.job_store import JobStore


def test_job_store_lifecycle():
    store = JobStore()
    created = store.create()
    assert created.status == "queued"

    updated = store.update(
        created.job_id,
        status="running",
        stage="pdf_intake",
        progress=10,
        message="Working",
    )
    assert updated.status == "running"
    assert store.get(created.job_id).progress == 10


def test_job_store_artifact_lookup(tmp_path):
    store = JobStore()
    created = store.create()
    artifact = tmp_path / "review.json"
    artifact.write_text("{}", encoding="utf-8")
    store.set_artifacts(created.job_id, {"review_spec": artifact})

    assert store.artifact_path(created.job_id, "review_spec") == artifact.resolve()
    assert store.artifact_path(created.job_id, "unknown") is None
