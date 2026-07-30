"""Persistence operations for Human Review Studio v0.9."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from schemas.studio_schema import (
    ClaimProvenanceRecord,
    FigureRecord,
    FigureUpdate,
    ReviewVersionRecord,
    SectionApprovalRecord,
    SourceEvidenceLink,
)
from storage.database import Database


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _review_version(row) -> ReviewVersionRecord:
    return ReviewVersionRecord(
        project_id=row["project_id"],
        version_number=row["version_number"],
        json_path=row["json_path"],
        change_summary=row["change_summary"],
        created_at_utc=row["created_at_utc"],
    )


def _figure(row) -> FigureRecord:
    return FigureRecord(
        figure_id=row["figure_id"],
        project_id=row["project_id"],
        source_id=row["source_id"],
        source_sha256=row["source_sha256"],
        page_number=row["page_number"],
        clip_norm=json.loads(row["clip_norm_json"]),
        render_dpi=row["render_dpi"],
        image_path=row["image_path"],
        caption=row["caption"],
        source_note=row["source_note"],
        alt_text=row["alt_text"],
        interpretation=json.loads(row["interpretation_json"] or "[]"),
        status=row["status"],
        created_at_utc=row["created_at_utc"],
        updated_at_utc=row["updated_at_utc"],
    )


def _provenance(row) -> ClaimProvenanceRecord:
    return ClaimProvenanceRecord(
        project_id=row["project_id"],
        claim_id=row["claim_id"],
        section_title=row["section_title"],
        claim_text=row["claim_text"],
        source_links=[
            SourceEvidenceLink.model_validate(item)
            for item in json.loads(row["source_links_json"] or "[]")
        ],
        status=row["status"],
        reviewer_note=row["reviewer_note"],
        reviewed_at_utc=row["reviewed_at_utc"],
    )


def _approval(row) -> SectionApprovalRecord:
    return SectionApprovalRecord(
        project_id=row["project_id"],
        section_index=row["section_index"],
        section_title=row["section_title"],
        status=row["status"],
        reviewer_note=row["reviewer_note"],
        reviewed_at_utc=row["reviewed_at_utc"],
    )


class StudioRepository:
    """Typed repository for review versions, figures, and approvals."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def create_review_version(
        self,
        project_id: str,
        json_path: str | Path,
        change_summary: str,
    ) -> ReviewVersionRecord:
        now = utc_now()

        with self.database.transaction() as connection:
            row = connection.execute(
                """
                SELECT COALESCE(MAX(version_number), 0) + 1 AS next_version
                FROM review_versions WHERE project_id=?
                """,
                (project_id,),
            ).fetchone()
            version = int(row["next_version"])
            connection.execute(
                """
                INSERT INTO review_versions(
                    project_id, version_number, json_path,
                    change_summary, created_at_utc
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    project_id,
                    version,
                    str(Path(json_path).resolve()),
                    change_summary,
                    now,
                ),
            )
            connection.execute(
                """
                UPDATE projects
                SET active_review_version=?, status='completed', updated_at_utc=?
                WHERE project_id=?
                """,
                (version, now, project_id),
            )

        record = self.get_review_version(project_id, version)
        assert record is not None
        return record

    def get_review_version(
        self,
        project_id: str,
        version_number: int,
    ) -> ReviewVersionRecord | None:
        connection = self.database.connect()
        try:
            row = connection.execute(
                """
                SELECT * FROM review_versions
                WHERE project_id=? AND version_number=?
                """,
                (project_id, version_number),
            ).fetchone()
            return _review_version(row) if row else None
        finally:
            connection.close()

    def list_review_versions(self, project_id: str) -> list[ReviewVersionRecord]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT * FROM review_versions
                WHERE project_id=? ORDER BY version_number DESC
                """,
                (project_id,),
            ).fetchall()
            return [_review_version(row) for row in rows]
        finally:
            connection.close()

    def set_active_review_version(self, project_id: str, version_number: int) -> None:
        if self.get_review_version(project_id, version_number) is None:
            raise KeyError((project_id, version_number))

        with self.database.transaction() as connection:
            connection.execute(
                """
                UPDATE projects SET active_review_version=?, updated_at_utc=?
                WHERE project_id=?
                """,
                (version_number, utc_now(), project_id),
            )

    def create_figure(
        self,
        *,
        project_id: str,
        source_id: str,
        source_sha256: str,
        page_number: int,
        clip_norm: list[float],
        render_dpi: int,
        image_path: str | Path,
        caption: str,
        source_note: str,
        alt_text: str | None,
        interpretation: list[str],
        status: str = "draft",
    ) -> FigureRecord:
        figure_id = uuid4().hex
        now = utc_now()

        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO studio_figures(
                    figure_id, project_id, source_id, source_sha256,
                    page_number, clip_norm_json, render_dpi, image_path,
                    caption, source_note, alt_text, interpretation_json,
                    status, created_at_utc, updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    figure_id,
                    project_id,
                    source_id,
                    source_sha256,
                    page_number,
                    json.dumps(clip_norm),
                    render_dpi,
                    str(Path(image_path).resolve()),
                    caption,
                    source_note,
                    alt_text,
                    json.dumps(interpretation, ensure_ascii=False),
                    status,
                    now,
                    now,
                ),
            )

        record = self.get_figure(figure_id)
        assert record is not None
        return record

    def update_figure_path(
        self,
        figure_id: str,
        image_path: str | Path,
    ) -> FigureRecord:
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE studio_figures
                SET image_path=?, updated_at_utc=?
                WHERE figure_id=?
                """,
                (str(Path(image_path).resolve()), utc_now(), figure_id),
            )
            if cursor.rowcount == 0:
                raise KeyError(figure_id)
        record = self.get_figure(figure_id)
        assert record is not None
        return record

    def get_figure(self, figure_id: str) -> FigureRecord | None:
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT * FROM studio_figures WHERE figure_id=?",
                (figure_id,),
            ).fetchone()
            return _figure(row) if row else None
        finally:
            connection.close()

    def list_figures(self, project_id: str) -> list[FigureRecord]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT * FROM studio_figures
                WHERE project_id=? ORDER BY created_at_utc DESC
                """,
                (project_id,),
            ).fetchall()
            return [_figure(row) for row in rows]
        finally:
            connection.close()

    def update_figure(self, figure_id: str, request: FigureUpdate) -> FigureRecord:
        changes = request.model_dump(exclude_none=True)

        if "interpretation" in changes:
            changes["interpretation_json"] = json.dumps(
                changes.pop("interpretation"), ensure_ascii=False
            )

        if not changes:
            record = self.get_figure(figure_id)
            if record is None:
                raise KeyError(figure_id)
            return record

        changes["updated_at_utc"] = utc_now()
        assignments = ", ".join(f"{key}=?" for key in changes)
        values = list(changes.values()) + [figure_id]

        with self.database.transaction() as connection:
            cursor = connection.execute(
                f"UPDATE studio_figures SET {assignments} WHERE figure_id=?",
                values,
            )
            if cursor.rowcount == 0:
                raise KeyError(figure_id)

        record = self.get_figure(figure_id)
        assert record is not None
        return record

    def delete_figure(self, figure_id: str) -> FigureRecord | None:
        record = self.get_figure(figure_id)
        if record is None:
            return None

        with self.database.transaction() as connection:
            connection.execute(
                "DELETE FROM studio_figures WHERE figure_id=?",
                (figure_id,),
            )
        return record

    def replace_provenance(
        self,
        project_id: str,
        records: list[ClaimProvenanceRecord],
    ) -> None:
        with self.database.transaction() as connection:
            connection.execute(
                "DELETE FROM claim_provenance WHERE project_id=?",
                (project_id,),
            )
            for record in records:
                connection.execute(
                    """
                    INSERT INTO claim_provenance(
                        project_id, claim_id, section_title, claim_text,
                        source_links_json, status, reviewer_note, reviewed_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        project_id,
                        record.claim_id,
                        record.section_title,
                        record.claim_text,
                        json.dumps(
                            [item.model_dump() for item in record.source_links],
                            ensure_ascii=False,
                        ),
                        record.status,
                        record.reviewer_note,
                        record.reviewed_at_utc,
                    ),
                )

    def list_provenance(self, project_id: str) -> list[ClaimProvenanceRecord]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT * FROM claim_provenance
                WHERE project_id=? ORDER BY claim_id
                """,
                (project_id,),
            ).fetchall()
            return [_provenance(row) for row in rows]
        finally:
            connection.close()

    def update_provenance(
        self,
        project_id: str,
        claim_id: str,
        *,
        status: str,
        reviewer_note: str | None,
    ) -> ClaimProvenanceRecord:
        reviewed_at = utc_now() if status in {"user_verified", "rejected"} else None
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE claim_provenance
                SET status=?, reviewer_note=?, reviewed_at_utc=?
                WHERE project_id=? AND claim_id=?
                """,
                (status, reviewer_note, reviewed_at, project_id, claim_id),
            )
            if cursor.rowcount == 0:
                raise KeyError((project_id, claim_id))

        return next(
            item for item in self.list_provenance(project_id)
            if item.claim_id == claim_id
        )

    def upsert_section_approval(
        self,
        record: SectionApprovalRecord,
    ) -> SectionApprovalRecord:
        reviewed_at = (
            utc_now()
            if record.status in {"reviewed", "approved", "rejected"}
            else None
        )
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO section_approvals(
                    project_id, section_index, section_title, status,
                    reviewer_note, reviewed_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id, section_index) DO UPDATE SET
                    section_title=excluded.section_title,
                    status=excluded.status,
                    reviewer_note=excluded.reviewer_note,
                    reviewed_at_utc=excluded.reviewed_at_utc
                """,
                (
                    record.project_id,
                    record.section_index,
                    record.section_title,
                    record.status,
                    record.reviewer_note,
                    reviewed_at,
                ),
            )
        return SectionApprovalRecord(
            **record.model_dump(exclude={"reviewed_at_utc"}),
            reviewed_at_utc=reviewed_at,
        )

    def list_section_approvals(self, project_id: str) -> list[SectionApprovalRecord]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT * FROM section_approvals
                WHERE project_id=? ORDER BY section_index
                """,
                (project_id,),
            ).fetchall()
            return [_approval(row) for row in rows]
        finally:
            connection.close()
