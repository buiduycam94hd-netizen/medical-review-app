"""Project and source lifecycle service for the local-first backend."""

from __future__ import annotations

import hashlib
import io
import shutil
import zipfile
from pathlib import Path

from PIL import Image

from schemas.project_schema import (
    ProjectCreate,
    ProjectDetail,
    ProjectRecord,
    ProjectUpdate,
    SourceRecord,
    SourceUpdate,
)
from services.source_intake import SUPPORTED_EXTENSIONS
from services.workspace_manager import safe_name
from storage.repository import AppRepository


MAX_PROJECT_SOURCES = 5
MAX_SOURCE_BYTES = 50 * 1024 * 1024
MAX_PROJECT_BYTES = 100 * 1024 * 1024


class ProjectService:
    """Enforce workspace, upload, and source-count invariants."""

    def __init__(
        self,
        repository: AppRepository,
        projects_root: str | Path,
    ) -> None:
        self.repository = repository
        self.projects_root = Path(projects_root).expanduser().resolve()
        self.projects_root.mkdir(parents=True, exist_ok=True)

    def create_project(self, request: ProjectCreate) -> ProjectRecord:
        placeholder = self.projects_root / "pending"
        project = self.repository.create_project(request, placeholder)
        workspace = self.projects_root / project.project_id
        workspace.mkdir(parents=True, exist_ok=False)

        for directory in (
            "sources",
            "intake",
            "artifacts",
            "runs",
        ):
            (workspace / directory).mkdir(parents=True, exist_ok=True)

        updated = self.repository.update_project(
            project.project_id,
            ProjectUpdate(),
        )
        # Repository update with no fields leaves the placeholder unchanged,
        # so set the internal path directly in one local transaction.
        with self.repository.database.transaction() as connection:
            connection.execute(
                """
                UPDATE projects
                SET workspace_path=?, updated_at_utc=?
                WHERE project_id=?
                """,
                (
                    str(workspace),
                    updated.updated_at_utc,
                    project.project_id,
                ),
            )

        result = self.repository.get_project(project.project_id)
        assert result is not None
        return result

    def get_detail(self, project_id: str) -> ProjectDetail | None:
        project = self.repository.get_project(project_id)

        if project is None:
            return None

        return ProjectDetail(
            project=project,
            sources=self.repository.list_sources(project_id),
            jobs=self.repository.list_jobs(project_id),
        )

    def update_project(
        self,
        project_id: str,
        request: ProjectUpdate,
    ) -> ProjectRecord:
        return self.repository.update_project(project_id, request)

    def delete_project(self, project_id: str) -> bool:
        project = self.repository.get_project(project_id)

        if project is None:
            return False

        deleted = self.repository.delete_project(project_id)

        if deleted:
            workspace = Path(project.workspace_path)
            if workspace.exists():
                shutil.rmtree(workspace)

        return deleted

    def add_source(
        self,
        project_id: str,
        *,
        original_name: str,
        content: bytes,
        media_type: str | None,
        role: str | None = None,
        source_kind: str = "other",
    ) -> SourceRecord:
        project = self.repository.get_project(project_id)

        if project is None:
            raise KeyError(project_id)

        if self.repository.count_sources(project_id) >= MAX_PROJECT_SOURCES:
            raise ValueError(
                f"A project may contain at most {MAX_PROJECT_SOURCES} sources."
            )

        if not content:
            raise ValueError("The uploaded source is empty.")

        if len(content) > MAX_SOURCE_BYTES:
            raise ValueError("A single source may not exceed 50 MB.")

        current_total = self.repository.total_source_bytes(project_id)
        if current_total + len(content) > MAX_PROJECT_BYTES:
            raise ValueError("Total project uploads may not exceed 100 MB.")

        extension = Path(original_name).suffix.lower()
        if extension not in SUPPORTED_EXTENSIONS:
            raise ValueError(
                "Supported source types: PDF, DOCX, PNG, JPG, JPEG."
            )

        self._validate_magic(extension, content)
        digest = hashlib.sha256(content).hexdigest()
        duplicate = self.repository.find_source_by_hash(project_id, digest)

        if duplicate is not None:
            raise ValueError(
                f"This source is already in the project: {duplicate.original_name}"
            )

        existing = self.repository.list_sources(project_id)
        selected_role = role or ("primary" if not existing else "supplemental")

        if selected_role not in {"primary", "supplemental"}:
            raise ValueError("role must be primary or supplemental.")

        workspace = Path(project.workspace_path)
        stem = safe_name(Path(original_name).stem, fallback="source")
        stored_name = f"{digest[:12]}_{stem}{extension}"
        target = workspace / "sources" / stored_name
        target.write_bytes(content)

        try:
            return self.repository.add_source(
                project_id=project_id,
                original_name=Path(original_name).name,
                stored_name=stored_name,
                file_path=target,
                sha256=digest,
                media_type=media_type or self._default_media_type(extension),
                extension=extension,
                source_kind=source_kind,
                role=selected_role,
                size_bytes=len(content),
            )
        except Exception:
            target.unlink(missing_ok=True)
            raise

    def update_source(
        self,
        project_id: str,
        source_id: str,
        request: SourceUpdate,
    ) -> SourceRecord:
        source = self.repository.get_source(source_id)

        if source is None or source.project_id != project_id:
            raise KeyError(source_id)

        updated = self.repository.update_source(source_id, request)

        if updated.role == "primary":
            for other in self.repository.list_sources(project_id):
                if other.source_id != source_id and other.role == "primary":
                    self.repository.update_source(
                        other.source_id,
                        SourceUpdate(role="supplemental"),
                    )

        return updated

    def delete_source(self, project_id: str, source_id: str) -> bool:
        source = self.repository.get_source(source_id)

        if source is None or source.project_id != project_id:
            return False

        deleted = self.repository.delete_source(source_id)

        if deleted:
            Path(source.file_path).unlink(missing_ok=True)
            if source.intake_json_path:
                Path(source.intake_json_path).unlink(missing_ok=True)

        remaining = self.repository.list_sources(project_id)
        if remaining and not any(item.role == "primary" for item in remaining):
            self.repository.update_source(
                remaining[0].source_id,
                SourceUpdate(role="primary"),
            )

        return deleted

    @staticmethod
    def _validate_magic(extension: str, content: bytes) -> None:
        if extension == ".pdf":
            if not content.lstrip().startswith(b"%PDF-"):
                raise ValueError("The file does not have a valid PDF header.")
            return

        if extension == ".docx":
            try:
                with zipfile.ZipFile(io.BytesIO(content)) as archive:
                    names = set(archive.namelist())
                    required = {"[Content_Types].xml", "word/document.xml"}
                    if not required <= names:
                        raise ValueError("The DOCX package is incomplete.")
            except zipfile.BadZipFile as exc:
                raise ValueError("The DOCX file is not a valid ZIP package.") from exc
            return

        try:
            with Image.open(io.BytesIO(content)) as image:
                image.verify()
                actual = (image.format or "").upper()
        except Exception as exc:
            raise ValueError("The image file is invalid or damaged.") from exc

        allowed = {"PNG"} if extension == ".png" else {"JPEG"}
        if actual not in allowed:
            raise ValueError(
                f"Image content type {actual or 'unknown'} does not match {extension}."
            )

    @staticmethod
    def _default_media_type(extension: str) -> str:
        return {
            ".pdf": "application/pdf",
            ".docx": (
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            ),
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
        }[extension]
