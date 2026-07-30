"""Repository layer for local project persistence."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from schemas.project_schema import (
    JobRecord,
    ProjectCreate,
    ProjectRecord,
    ProjectUpdate,
    SourceRecord,
    SourceUpdate,
)
from storage.database import Database


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _bool(value: object) -> bool:
    return bool(int(value)) if value is not None else False


def _project_from_row(row) -> ProjectRecord:
    return ProjectRecord(
        project_id=row["project_id"],
        title=row["title"],
        topic=row["topic"],
        audience=row["audience"],
        language=row["language"],
        detail_level=row["detail_level"],
        retention_policy=row["retention_policy"],
        status=row["status"],
        active_review_version=row["active_review_version"],
        workspace_path=row["workspace_path"],
        downloaded_at_utc=row["downloaded_at_utc"],
        created_at_utc=row["created_at_utc"],
        updated_at_utc=row["updated_at_utc"],
    )


def _source_from_row(row) -> SourceRecord:
    return SourceRecord(
        source_id=row["source_id"],
        project_id=row["project_id"],
        original_name=row["original_name"],
        stored_name=row["stored_name"],
        file_path=row["file_path"],
        sha256=row["sha256"],
        media_type=row["media_type"],
        extension=row["extension"],
        source_kind=row["source_kind"],
        role=row["role"],
        organization=row["organization"],
        publication_year=row["publication_year"],
        enabled=_bool(row["enabled"]),
        status=row["status"],
        size_bytes=row["size_bytes"],
        page_count=row["page_count"],
        metadata=json.loads(row["metadata_json"] or "{}"),
        intake_json_path=row["intake_json_path"],
        created_at_utc=row["created_at_utc"],
        updated_at_utc=row["updated_at_utc"],
    )


def _job_from_row(row) -> JobRecord:
    quality_raw = row["quality_passed"]
    quality_passed = None if quality_raw is None else _bool(quality_raw)
    return JobRecord(
        job_id=row["job_id"],
        project_id=row["project_id"],
        status=row["status"],
        stage=row["stage"],
        progress=row["progress"],
        message=row["message"],
        error=row["error"],
        mode=row["mode"],
        fail_on_warning=_bool(row["fail_on_warning"]),
        quality_passed=quality_passed,
        metrics=json.loads(row["metrics_json"] or "{}"),
        downloads=json.loads(row["downloads_json"] or "{}"),
        cancel_requested=_bool(row["cancel_requested"]),
        created_at_utc=row["created_at_utc"],
        updated_at_utc=row["updated_at_utc"],
    )


class AppRepository:
    """Typed CRUD operations for projects, sources, jobs, and artifacts."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def create_project(
        self,
        request: ProjectCreate,
        workspace_path: str | Path,
    ) -> ProjectRecord:
        project_id = uuid4().hex
        now = utc_now()

        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO projects(
                    project_id, title, topic, audience, language,
                    detail_level, retention_policy, status,
                    active_review_version, workspace_path,
                    created_at_utc, updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'draft', 0, ?, ?, ?)
                """,
                (
                    project_id,
                    request.title,
                    request.topic,
                    request.audience,
                    request.language,
                    request.detail_level,
                    request.retention_policy,
                    str(Path(workspace_path).resolve()),
                    now,
                    now,
                ),
            )

        project = self.get_project(project_id)
        assert project is not None
        return project

    def get_project(self, project_id: str) -> ProjectRecord | None:
        connection = self.database.connect()

        try:
            row = connection.execute(
                "SELECT * FROM projects WHERE project_id=?",
                (project_id,),
            ).fetchone()
            return _project_from_row(row) if row else None
        finally:
            connection.close()

    def list_projects(self, limit: int = 100) -> list[ProjectRecord]:
        connection = self.database.connect()

        try:
            rows = connection.execute(
                """
                SELECT * FROM projects
                ORDER BY updated_at_utc DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [_project_from_row(row) for row in rows]
        finally:
            connection.close()

    def update_project(
        self,
        project_id: str,
        request: ProjectUpdate,
    ) -> ProjectRecord:
        changes = request.model_dump(exclude_none=True)

        if not changes:
            project = self.get_project(project_id)
            if project is None:
                raise KeyError(project_id)
            return project

        assignments = ", ".join(f"{key}=?" for key in changes)
        values = list(changes.values())
        values.extend([utc_now(), project_id])

        with self.database.transaction() as connection:
            cursor = connection.execute(
                f"""
                UPDATE projects
                SET {assignments}, updated_at_utc=?
                WHERE project_id=?
                """,
                values,
            )

            if cursor.rowcount == 0:
                raise KeyError(project_id)

        project = self.get_project(project_id)
        assert project is not None
        return project

    def set_project_status(
        self,
        project_id: str,
        status: str,
        *,
        active_review_version: int | None = None,
    ) -> None:
        with self.database.transaction() as connection:
            if active_review_version is None:
                connection.execute(
                    """
                    UPDATE projects
                    SET status=?, updated_at_utc=?
                    WHERE project_id=?
                    """,
                    (status, utc_now(), project_id),
                )
            else:
                connection.execute(
                    """
                    UPDATE projects
                    SET status=?, active_review_version=?, updated_at_utc=?
                    WHERE project_id=?
                    """,
                    (
                        status,
                        active_review_version,
                        utc_now(),
                        project_id,
                    ),
                )

    def mark_project_downloaded(self, project_id: str) -> None:
        now = utc_now()
        with self.database.transaction() as connection:
            connection.execute(
                """
                UPDATE projects
                SET downloaded_at_utc=?, updated_at_utc=?
                WHERE project_id=?
                """,
                (now, now, project_id),
            )

    def delete_project(self, project_id: str) -> bool:
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "DELETE FROM projects WHERE project_id=?",
                (project_id,),
            )
            return bool(cursor.rowcount)

    def add_source(
        self,
        *,
        project_id: str,
        original_name: str,
        stored_name: str,
        file_path: str | Path,
        sha256: str,
        media_type: str,
        extension: str,
        source_kind: str,
        role: str,
        size_bytes: int,
    ) -> SourceRecord:
        source_id = uuid4().hex
        now = utc_now()

        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO sources(
                    source_id, project_id, original_name, stored_name,
                    file_path, sha256, media_type, extension, source_kind,
                    role, enabled, status, size_bytes, metadata_json,
                    created_at_utc, updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'uploaded', ?, '{}', ?, ?)
                """,
                (
                    source_id,
                    project_id,
                    original_name,
                    stored_name,
                    str(Path(file_path).resolve()),
                    sha256,
                    media_type,
                    extension,
                    source_kind,
                    role,
                    size_bytes,
                    now,
                    now,
                ),
            )

        source = self.get_source(source_id)
        assert source is not None
        return source

    def get_source(self, source_id: str) -> SourceRecord | None:
        connection = self.database.connect()

        try:
            row = connection.execute(
                "SELECT * FROM sources WHERE source_id=?",
                (source_id,),
            ).fetchone()
            return _source_from_row(row) if row else None
        finally:
            connection.close()

    def find_source_by_hash(
        self,
        project_id: str,
        sha256: str,
    ) -> SourceRecord | None:
        connection = self.database.connect()

        try:
            row = connection.execute(
                """
                SELECT * FROM sources
                WHERE project_id=? AND sha256=?
                """,
                (project_id, sha256),
            ).fetchone()
            return _source_from_row(row) if row else None
        finally:
            connection.close()

    def list_sources(
        self,
        project_id: str,
        *,
        enabled_only: bool = False,
    ) -> list[SourceRecord]:
        connection = self.database.connect()

        try:
            sql = "SELECT * FROM sources WHERE project_id=?"
            params: list[object] = [project_id]

            if enabled_only:
                sql += " AND enabled=1"

            sql += " ORDER BY CASE role WHEN 'primary' THEN 0 ELSE 1 END, created_at_utc"
            rows = connection.execute(sql, params).fetchall()
            return [_source_from_row(row) for row in rows]
        finally:
            connection.close()

    def update_source(
        self,
        source_id: str,
        request: SourceUpdate,
    ) -> SourceRecord:
        changes = request.model_dump(exclude_none=True)

        if "enabled" in changes:
            changes["enabled"] = int(bool(changes["enabled"]))

        if not changes:
            source = self.get_source(source_id)
            if source is None:
                raise KeyError(source_id)
            return source

        assignments = ", ".join(f"{key}=?" for key in changes)
        values = list(changes.values())
        values.extend([utc_now(), source_id])

        with self.database.transaction() as connection:
            cursor = connection.execute(
                f"""
                UPDATE sources
                SET {assignments}, updated_at_utc=?
                WHERE source_id=?
                """,
                values,
            )

            if cursor.rowcount == 0:
                raise KeyError(source_id)

        source = self.get_source(source_id)
        assert source is not None
        return source

    def update_source_inspection(
        self,
        source_id: str,
        *,
        status: str,
        page_count: int | None,
        metadata: dict[str, object],
        intake_json_path: str | Path | None,
    ) -> None:
        with self.database.transaction() as connection:
            connection.execute(
                """
                UPDATE sources
                SET status=?, page_count=?, metadata_json=?,
                    intake_json_path=?, updated_at_utc=?
                WHERE source_id=?
                """,
                (
                    status,
                    page_count,
                    json.dumps(metadata, ensure_ascii=False),
                    str(Path(intake_json_path).resolve())
                    if intake_json_path is not None
                    else None,
                    utc_now(),
                    source_id,
                ),
            )

    def delete_source(self, source_id: str) -> bool:
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "DELETE FROM sources WHERE source_id=?",
                (source_id,),
            )
            return bool(cursor.rowcount)

    def count_sources(self, project_id: str) -> int:
        connection = self.database.connect()

        try:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM sources WHERE project_id=?",
                (project_id,),
            ).fetchone()
            return int(row["count"])
        finally:
            connection.close()

    def total_source_bytes(self, project_id: str) -> int:
        connection = self.database.connect()

        try:
            row = connection.execute(
                """
                SELECT COALESCE(SUM(size_bytes), 0) AS total
                FROM sources WHERE project_id=?
                """,
                (project_id,),
            ).fetchone()
            return int(row["total"])
        finally:
            connection.close()

    def create_job(
        self,
        *,
        project_id: str,
        mode: str,
        fail_on_warning: bool,
    ) -> JobRecord:
        job_id = uuid4().hex
        now = utc_now()

        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO jobs(
                    job_id, project_id, status, stage, progress, message,
                    mode, fail_on_warning, created_at_utc, updated_at_utc
                ) VALUES (?, ?, 'queued', 'queued', 0, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    project_id,
                    "Đã tiếp nhận yêu cầu.",
                    mode,
                    int(fail_on_warning),
                    now,
                    now,
                ),
            )

        job = self.get_job(job_id)
        assert job is not None
        return job

    def get_job(self, job_id: str) -> JobRecord | None:
        connection = self.database.connect()

        try:
            row = connection.execute(
                "SELECT * FROM jobs WHERE job_id=?",
                (job_id,),
            ).fetchone()
            return _job_from_row(row) if row else None
        finally:
            connection.close()

    def list_jobs(
        self,
        project_id: str,
        limit: int = 20,
    ) -> list[JobRecord]:
        connection = self.database.connect()

        try:
            rows = connection.execute(
                """
                SELECT * FROM jobs
                WHERE project_id=?
                ORDER BY created_at_utc DESC
                LIMIT ?
                """,
                (project_id, limit),
            ).fetchall()
            return [_job_from_row(row) for row in rows]
        finally:
            connection.close()

    def update_job(self, job_id: str, **changes: object) -> JobRecord:
        allowed = {
            "status",
            "stage",
            "progress",
            "message",
            "error",
            "quality_passed",
            "metrics",
            "downloads",
            "cancel_requested",
        }
        invalid = set(changes) - allowed

        if invalid:
            raise ValueError(f"Unsupported job fields: {sorted(invalid)}")

        normalized: dict[str, object] = {}

        for key, value in changes.items():
            if key in {"metrics", "downloads"}:
                normalized[f"{key}_json"] = json.dumps(
                    value or {},
                    ensure_ascii=False,
                )
            elif key in {
                "quality_passed",
                "cancel_requested",
            }:
                normalized[key] = None if value is None else int(bool(value))
            else:
                normalized[key] = value

        normalized["updated_at_utc"] = utc_now()
        assignments = ", ".join(f"{key}=?" for key in normalized)
        values = list(normalized.values()) + [job_id]

        with self.database.transaction() as connection:
            cursor = connection.execute(
                f"UPDATE jobs SET {assignments} WHERE job_id=?",
                values,
            )

            if cursor.rowcount == 0:
                raise KeyError(job_id)

        job = self.get_job(job_id)
        assert job is not None
        return job

    def request_cancel(self, job_id: str) -> JobRecord:
        return self.update_job(
            job_id,
            cancel_requested=True,
            message="Đã yêu cầu hủy; job sẽ dừng tại checkpoint an toàn.",
        )

    def register_artifacts(
        self,
        job_id: str,
        artifacts: dict[str, tuple[str | Path, str, str]],
    ) -> None:
        now = utc_now()

        with self.database.transaction() as connection:
            connection.execute(
                "DELETE FROM artifacts WHERE job_id=?",
                (job_id,),
            )

            for name, (path, download_name, media_type) in artifacts.items():
                connection.execute(
                    """
                    INSERT INTO artifacts(
                        job_id, artifact_name, file_path, download_name,
                        media_type, created_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        name,
                        str(Path(path).resolve()),
                        download_name,
                        media_type,
                        now,
                    ),
                )

    def get_artifact(
        self,
        job_id: str,
        artifact_name: str,
    ) -> tuple[Path, str, str] | None:
        connection = self.database.connect()

        try:
            row = connection.execute(
                """
                SELECT file_path, download_name, media_type
                FROM artifacts
                WHERE job_id=? AND artifact_name=?
                """,
                (job_id, artifact_name),
            ).fetchone()

            if not row:
                return None

            return (
                Path(row["file_path"]),
                row["download_name"],
                row["media_type"],
            )
        finally:
            connection.close()
