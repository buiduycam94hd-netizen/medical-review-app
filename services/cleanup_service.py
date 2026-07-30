"""Retention-policy cleanup for local project workspaces."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from services.project_service import ProjectService
from storage.repository import AppRepository


class CleanupService:
    """Delete expired projects while preserving active jobs."""

    def __init__(
        self,
        repository: AppRepository,
        project_service: ProjectService,
    ) -> None:
        self.repository = repository
        self.project_service = project_service

    def cleanup_expired(self) -> list[str]:
        now = datetime.now(timezone.utc)
        deleted: list[str] = []

        for project in self.repository.list_projects(limit=1000):
            jobs = self.repository.list_jobs(project.project_id, limit=100)

            if any(job.status in {"queued", "running"} for job in jobs):
                continue

            updated = datetime.fromisoformat(project.updated_at_utc)
            should_delete = False

            if project.retention_policy == "24h":
                should_delete = updated <= now - timedelta(hours=24)
            elif project.retention_policy == "7d":
                should_delete = updated <= now - timedelta(days=7)
            elif project.retention_policy == "after_download":
                should_delete = project.downloaded_at_utc is not None

            if should_delete and self.project_service.delete_project(project.project_id):
                deleted.append(project.project_id)

        return deleted
