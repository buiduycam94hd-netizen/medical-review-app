"""Figure discovery and touch-friendly normalized cropping for v0.9."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import fitz

from schemas.studio_schema import (
    FigureCandidateSelect,
    FigureCropCreate,
    FigureRecord,
    FigureScanResult,
    FigureView,
    ScanCandidateView,
    ScanPageView,
)
from services.figure_extractor import scan_pdf_figures
from services.figure_manifest_service import load_figure_manifest
from services.page_renderer import relative_bbox_to_points, render_page
from storage.repository import AppRepository
from storage.studio_repository import StudioRepository


class FigureStudioService:
    """Bridge persistent projects with the established v0.4 figure engine."""

    def __init__(
        self,
        repository: AppRepository,
        studio_repository: StudioRepository,
    ) -> None:
        self.repository = repository
        self.studio_repository = studio_repository

    def _project_and_source(self, project_id: str, source_id: str):
        project = self.repository.get_project(project_id)
        source = self.repository.get_source(source_id)

        if project is None:
            raise KeyError("project")
        if source is None or source.project_id != project_id:
            raise KeyError("source")
        if source.extension.lower() != ".pdf":
            raise ValueError("Figure Studio currently requires a PDF source.")

        return project, source

    @staticmethod
    def _scan_root(project_workspace: str | Path, source_id: str) -> Path:
        return Path(project_workspace) / "studio" / "figure_scans" / source_id

    def scan_source(self, project_id: str, source_id: str) -> FigureScanResult:
        project, source = self._project_and_source(project_id, source_id)
        scan_root = self._scan_root(project.workspace_path, source_id)
        manifest, _ = scan_pdf_figures(
            source.file_path,
            scan_root,
            render_page_previews=True,
            page_dpi=120,
            candidate_dpi=220,
        )

        pages = [
            ScanPageView(
                page_number=item.page_number,
                preview_url=(
                    f"/api/projects/{project_id}/sources/{source_id}/"
                    f"studio/pages/{item.page_number}"
                ),
            )
            for item in manifest.page_previews
        ]
        candidates: list[ScanCandidateView] = []

        for item in manifest.candidates:
            x0, y0, x1, y1 = item.bbox_points
            candidates.append(
                ScanCandidateView(
                    candidate_id=item.figure_id,
                    page_number=item.page_number,
                    clip_norm=[
                        x0 / item.page_width_points,
                        y0 / item.page_height_points,
                        x1 / item.page_width_points,
                        y1 / item.page_height_points,
                    ],
                    caption=item.caption or item.suggested_caption,
                    source_note=item.source_note,
                    image_url=(
                        f"/api/projects/{project_id}/sources/{source_id}/"
                        f"studio/candidates/{item.figure_id}"
                    ),
                    area_ratio=item.area_ratio,
                )
            )

        return FigureScanResult(
            source_id=source_id,
            page_count=manifest.page_count,
            pages=pages,
            candidates=candidates,
            warnings=manifest.warnings,
        )

    def _manifest_path(self, project_id: str, source_id: str) -> Path:
        project, _ = self._project_and_source(project_id, source_id)
        return self._scan_root(project.workspace_path, source_id) / "figure_manifest.json"

    def page_preview_path(
        self,
        project_id: str,
        source_id: str,
        page_number: int,
    ) -> Path:
        project, source = self._project_and_source(project_id, source_id)
        output = (
            self._scan_root(project.workspace_path, source_id)
            / "page_previews"
            / f"page_{page_number:04d}.png"
        )

        if not output.exists():
            render_page(source.file_path, page_number, output, dpi=120)

        return output

    def candidate_image_path(
        self,
        project_id: str,
        source_id: str,
        candidate_id: str,
    ) -> Path:
        manifest = load_figure_manifest(self._manifest_path(project_id, source_id))
        candidate = next(
            (item for item in manifest.candidates if item.figure_id == candidate_id),
            None,
        )
        if candidate is None:
            raise KeyError(candidate_id)
        path = Path(candidate.image_path).resolve()
        if not path.exists():
            raise FileNotFoundError(path)
        return path

    def create_crop(
        self,
        project_id: str,
        request: FigureCropCreate,
    ) -> FigureView:
        project, source = self._project_and_source(project_id, request.source_id)
        output_dir = Path(project.workspace_path) / "studio" / "figures"
        output_dir.mkdir(parents=True, exist_ok=True)

        document = fitz.open(source.file_path)
        try:
            if document.needs_pass:
                raise RuntimeError("The PDF is password protected.")
            if request.page_number > len(document):
                raise ValueError(
                    f"page_number must be between 1 and {len(document)}."
                )
            page = document[request.page_number - 1]
            clip_points = relative_bbox_to_points(request.clip_norm, page.rect)
        finally:
            document.close()

        temporary = output_dir / f"crop_pending_{uuid4().hex}.png"
        _, _, _, _ = render_page(
            source.file_path,
            request.page_number,
            temporary,
            dpi=request.render_dpi,
            clip_points=clip_points,
        )
        record = self.studio_repository.create_figure(
            project_id=project_id,
            source_id=source.source_id,
            source_sha256=source.sha256,
            page_number=request.page_number,
            clip_norm=request.clip_norm,
            render_dpi=request.render_dpi,
            image_path=temporary,
            caption=request.caption,
            source_note=request.source_note,
            alt_text=request.alt_text,
            interpretation=request.interpretation,
            status="draft",
        )
        final_path = output_dir / f"figure_{record.figure_id}.png"
        temporary.replace(final_path)
        record = self.studio_repository.update_figure_path(
            record.figure_id,
            final_path,
        )
        return self.to_view(record)

    def select_candidate(
        self,
        project_id: str,
        request: FigureCandidateSelect,
    ) -> FigureView:
        project, source = self._project_and_source(project_id, request.source_id)
        manifest = load_figure_manifest(self._manifest_path(project_id, source.source_id))
        candidate = next(
            (
                item
                for item in manifest.candidates
                if item.figure_id == request.candidate_id
            ),
            None,
        )
        if candidate is None:
            raise KeyError(request.candidate_id)

        x0, y0, x1, y1 = candidate.bbox_points
        clip_norm = [
            x0 / candidate.page_width_points,
            y0 / candidate.page_height_points,
            x1 / candidate.page_width_points,
            y1 / candidate.page_height_points,
        ]
        output_dir = Path(project.workspace_path) / "studio" / "figures"
        output_dir.mkdir(parents=True, exist_ok=True)
        copied = output_dir / f"selected_{candidate.figure_id}.png"
        copied.write_bytes(Path(candidate.image_path).read_bytes())

        record = self.studio_repository.create_figure(
            project_id=project_id,
            source_id=source.source_id,
            source_sha256=source.sha256,
            page_number=candidate.page_number,
            clip_norm=clip_norm,
            render_dpi=220,
            image_path=copied,
            caption=(
                request.caption
                or candidate.caption
                or candidate.suggested_caption
                or f"Hình trích từ trang {candidate.page_number}"
            ),
            source_note=(
                request.source_note
                or candidate.source_note
                or f"Nguồn: {source.original_name}, trang {candidate.page_number}."
            ),
            alt_text=(
                request.alt_text
                or candidate.alt_text
                or f"Hình trích từ {source.original_name}, trang {candidate.page_number}"
            ),
            interpretation=[],
            status="selected",
        )
        return self.to_view(record)

    def list_figures(self, project_id: str) -> list[FigureView]:
        if self.repository.get_project(project_id) is None:
            raise KeyError(project_id)
        return [self.to_view(item) for item in self.studio_repository.list_figures(project_id)]

    @staticmethod
    def to_view(record: FigureRecord) -> FigureView:
        return FigureView(
            figure=record,
            image_url=f"/api/projects/{record.project_id}/studio/figures/{record.figure_id}/image",
        )

    def figure_image_path(self, project_id: str, figure_id: str) -> Path:
        record = self.studio_repository.get_figure(figure_id)
        if record is None or record.project_id != project_id:
            raise KeyError(figure_id)
        path = Path(record.image_path).resolve()
        if not path.exists():
            raise FileNotFoundError(path)
        return path

    def delete_figure(self, project_id: str, figure_id: str) -> bool:
        record = self.studio_repository.get_figure(figure_id)
        if record is None or record.project_id != project_id:
            return False
        removed = self.studio_repository.delete_figure(figure_id)
        if removed is not None:
            Path(removed.image_path).unlink(missing_ok=True)
        return removed is not None
