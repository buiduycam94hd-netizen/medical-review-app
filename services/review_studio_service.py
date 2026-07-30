"""Versioned ReviewSpec editing, rewrite, figures, and provenance."""

from __future__ import annotations

import json
import re
from pathlib import Path

from core.ai_settings import AISettings
from schemas.quality_gate_schema import QualityGateReport
from schemas.review_schema import FigureBlock, ReviewSpec
from schemas.studio_schema import (
    ClaimProvenanceRecord,
    FigureInsertRequest,
    ReviewSnapshot,
    SectionRewritePayload,
    SectionRewriteRequest,
    SourceEvidenceLink,
)
from services.claim_extractor import extract_numeric_tokens
from services.gemini_client import GeminiStructuredClient
from storage.repository import AppRepository
from storage.studio_repository import StudioRepository


_CITATION_PATTERN = re.compile(r"\[(?:\d+(?:\s*[-,]\s*\d+)*)\]")


class ReviewStudioService:
    """Maintain immutable ReviewSpec versions and human-review metadata."""

    def __init__(
        self,
        repository: AppRepository,
        studio_repository: StudioRepository,
    ) -> None:
        self.repository = repository
        self.studio_repository = studio_repository

    def _project(self, project_id: str):
        project = self.repository.get_project(project_id)
        if project is None:
            raise KeyError(project_id)
        return project

    def _latest_pipeline_review(self, project_id: str) -> Path:
        for job in self.repository.list_jobs(project_id):
            artifact = self.repository.get_artifact(job.job_id, "review_spec")
            if artifact is None:
                continue
            path = artifact[0]
            if path.exists():
                return path
        raise FileNotFoundError(
            "Project chưa có review_spec.json. Hãy chạy pipeline trước."
        )

    def _write_version(
        self,
        project_id: str,
        review: ReviewSpec,
        change_summary: str,
    ) -> ReviewSnapshot:
        project = self._project(project_id)
        versions_dir = Path(project.workspace_path) / "studio" / "review_versions"
        versions_dir.mkdir(parents=True, exist_ok=True)
        next_version = len(self.studio_repository.list_review_versions(project_id)) + 1
        path = versions_dir / f"review_v{next_version:04d}.json"
        path.write_text(review.model_dump_json(indent=2), encoding="utf-8")
        record = self.studio_repository.create_review_version(
            project_id,
            path,
            change_summary,
        )
        self.refresh_provenance(project_id, review)
        return ReviewSnapshot(version=record, review=review)

    def ensure_initial_version(self, project_id: str) -> ReviewSnapshot:
        project = self._project(project_id)
        versions = self.studio_repository.list_review_versions(project_id)

        if versions:
            version_number = project.active_review_version or versions[0].version_number
            record = self.studio_repository.get_review_version(
                project_id,
                version_number,
            ) or versions[0]
            review = ReviewSpec.model_validate_json(
                Path(record.json_path).read_text(encoding="utf-8")
            )
            return ReviewSnapshot(version=record, review=review)

        source = self._latest_pipeline_review(project_id)
        review = ReviewSpec.model_validate_json(source.read_text(encoding="utf-8"))
        return self._write_version(
            project_id,
            review,
            "Import ReviewSpec from completed pipeline",
        )

    def save_review(
        self,
        project_id: str,
        review: ReviewSpec,
        change_summary: str,
    ) -> ReviewSnapshot:
        self._project(project_id)
        return self._write_version(project_id, review, change_summary)

    def activate_version(
        self,
        project_id: str,
        version_number: int,
    ) -> ReviewSnapshot:
        self._project(project_id)
        record = self.studio_repository.get_review_version(
            project_id,
            version_number,
        )
        if record is None:
            raise KeyError((project_id, version_number))
        self.studio_repository.set_active_review_version(project_id, version_number)
        review = ReviewSpec.model_validate_json(
            Path(record.json_path).read_text(encoding="utf-8")
        )
        self.refresh_provenance(project_id, review)
        return ReviewSnapshot(version=record, review=review)

    def insert_figure(
        self,
        project_id: str,
        figure_id: str,
        request: FigureInsertRequest,
    ) -> ReviewSnapshot:
        snapshot = self.ensure_initial_version(project_id)
        figure = self.studio_repository.get_figure(figure_id)
        project = self._project(project_id)

        if figure is None or figure.project_id != project_id:
            raise KeyError(figure_id)
        if figure.status != "selected":
            raise ValueError("Figure must be selected before insertion.")
        if request.section_index >= len(snapshot.review.sections):
            raise IndexError(request.section_index)

        image_path = Path(figure.image_path).resolve()
        try:
            stored_path = str(image_path.relative_to(Path(project.workspace_path).resolve()))
        except ValueError:
            stored_path = str(image_path)

        block = FigureBlock(
            type="figure",
            path=stored_path,
            caption=figure.caption,
            source_note=figure.source_note,
            width_cm=request.width_cm,
            alt_text=figure.alt_text,
            required=True,
        )
        review = snapshot.review.model_copy(deep=True)
        blocks = review.sections[request.section_index].blocks

        if request.block_index is None or request.block_index >= len(blocks):
            blocks.append(block)
        else:
            blocks.insert(request.block_index, block)

        return self._write_version(
            project_id,
            review,
            request.change_summary,
        )

    def normalize_references(self, project_id: str) -> ReviewSnapshot:
        snapshot = self.ensure_initial_version(project_id)
        sources = self.repository.list_sources(project_id, enabled_only=True)
        references: list[str] = []

        for source in sources:
            parts = []
            if source.organization:
                parts.append(source.organization.rstrip("."))
            parts.append(source.original_name.rstrip("."))
            if source.publication_year:
                parts.append(str(source.publication_year))
            reference = ". ".join(parts).strip() + "."
            if reference.casefold() not in {item.casefold() for item in references}:
                references.append(reference)

        review = snapshot.review.model_copy(deep=True)
        review.references = references
        return self._write_version(
            project_id,
            review,
            "Normalize references from project sources",
        )

    @staticmethod
    def _section_text(section) -> str:
        return json.dumps(section.model_dump(), ensure_ascii=False)

    def rewrite_section(
        self,
        project_id: str,
        request: SectionRewriteRequest,
        *,
        api_key: str | None,
    ) -> ReviewSnapshot:
        snapshot = self.ensure_initial_version(project_id)
        if request.section_index >= len(snapshot.review.sections):
            raise IndexError(request.section_index)

        original = snapshot.review.sections[request.section_index]
        original_text = self._section_text(original)

        if request.mode == "mock":
            rewritten = original.model_copy(deep=True)
            for block in rewritten.blocks:
                if getattr(block, "type", None) == "paragraph":
                    block.text = (
                        block.text.rstrip()
                        + " [Bản mock: đã ghi nhận yêu cầu biên tập.]"
                    )
                    break
            payload = SectionRewritePayload(
                section=rewritten,
                notes=["MOCK MODE: no external AI call was made."],
            )
        else:
            if not api_key:
                raise ValueError("Gemini live rewrite requires a BYOK API key.")
            settings = AISettings.from_environment()
            client = GeminiStructuredClient(api_key=api_key, model=settings.model)
            try:
                prompt = (
                    "Rewrite exactly one medical-review section as structured JSON.\n"
                    "Do not invent evidence, numbers, citations, doses, or units.\n"
                    "Preserve the SectionSpec schema and the original language.\n\n"
                    f"INSTRUCTION:\n{request.instruction}\n\n"
                    f"ORIGINAL_SECTION_JSON:\n{original.model_dump_json(indent=2)}"
                )
                payload = client.generate_structured(
                    prompt,
                    SectionRewritePayload,
                    temperature=0.1,
                )
            finally:
                client.close()

        rewritten_text = self._section_text(payload.section)
        if request.preserve_numbers:
            before = set(extract_numeric_tokens(original_text))
            after = set(extract_numeric_tokens(rewritten_text))
            if before != after:
                raise ValueError(
                    "Rewrite changed numeric tokens; review was not saved."
                )
        if request.preserve_citations:
            before_citations = set(_CITATION_PATTERN.findall(original_text))
            after_citations = set(_CITATION_PATTERN.findall(rewritten_text))
            if before_citations != after_citations:
                raise ValueError(
                    "Rewrite changed citation tokens; review was not saved."
                )

        review = snapshot.review.model_copy(deep=True)
        review.sections[request.section_index] = payload.section
        return self._write_version(
            project_id,
            review,
            f"Rewrite section {request.section_index + 1}: {request.instruction[:160]}",
        )

    def refresh_provenance(
        self,
        project_id: str,
        review: ReviewSpec | None = None,
    ) -> list[ClaimProvenanceRecord]:
        if review is None:
            review = self.ensure_initial_version(project_id).review

        quality_path = None
        map_path = None
        for job in self.repository.list_jobs(project_id):
            quality = self.repository.get_artifact(job.job_id, "quality_report")
            page_map = self.repository.get_artifact(job.job_id, "source_page_map")
            if quality and page_map and quality[0].exists() and page_map[0].exists():
                quality_path = quality[0]
                map_path = page_map[0]
                break

        if quality_path is None or map_path is None:
            return self.studio_repository.list_provenance(project_id)

        report = QualityGateReport.model_validate_json(
            quality_path.read_text(encoding="utf-8")
        )
        page_map = json.loads(map_path.read_text(encoding="utf-8"))
        map_by_global = {int(item["global_page"]): item for item in page_map}
        evidence_by_claim = {item.claim_id: item for item in report.evidence}
        existing = {
            item.claim_id: item
            for item in self.studio_repository.list_provenance(project_id)
        }
        records: list[ClaimProvenanceRecord] = []

        for claim in report.claims:
            evidence = evidence_by_claim.get(claim.claim_id)
            grouped: dict[tuple[str, str], dict[str, object]] = {}
            if evidence is not None:
                for global_page in evidence.supporting_pages:
                    mapped = map_by_global.get(global_page)
                    if not mapped:
                        continue
                    key = (mapped["source_id"], mapped["source_file"])
                    entry = grouped.setdefault(
                        key,
                        {
                            "pages": [],
                            "score": evidence.best_score,
                        },
                    )
                    entry["pages"].append(int(mapped["source_page"]))

            links = [
                SourceEvidenceLink(
                    source_id=source_id,
                    source_file=source_file,
                    source_pages=sorted(set(value["pages"])),
                    evidence_score=float(value["score"]),
                )
                for (source_id, source_file), value in grouped.items()
            ]
            previous = existing.get(claim.claim_id)
            records.append(
                ClaimProvenanceRecord(
                    project_id=project_id,
                    claim_id=claim.claim_id,
                    section_title=claim.section_title,
                    claim_text=claim.text,
                    source_links=links,
                    status=(
                        previous.status
                        if previous is not None
                        else "machine_supported"
                        if links
                        else "unverified"
                    ),
                    reviewer_note=(previous.reviewer_note if previous else None),
                    reviewed_at_utc=(previous.reviewed_at_utc if previous else None),
                )
            )

        self.studio_repository.replace_provenance(project_id, records)
        return records
