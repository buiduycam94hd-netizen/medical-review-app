"""SQLite initialization and migrations through Medical Review App v0.9."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


SCHEMA_VERSION = 3


class Database:
    """Small SQLite wrapper with additive, local-first migrations."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.path,
            timeout=30,
            isolation_level=None,
            check_same_thread=False,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = NORMAL")
        return connection

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()

        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        connection = self.connect()

        try:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS app_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    audience TEXT NOT NULL,
                    language TEXT NOT NULL,
                    detail_level TEXT NOT NULL,
                    retention_policy TEXT NOT NULL,
                    status TEXT NOT NULL,
                    active_review_version INTEGER NOT NULL DEFAULT 0,
                    workspace_path TEXT NOT NULL,
                    downloaded_at_utc TEXT,
                    created_at_utc TEXT NOT NULL,
                    updated_at_utc TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sources (
                    source_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    original_name TEXT NOT NULL,
                    stored_name TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    extension TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    role TEXT NOT NULL,
                    organization TEXT,
                    publication_year INTEGER,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    page_count INTEGER,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    intake_json_path TEXT,
                    created_at_utc TEXT NOT NULL,
                    updated_at_utc TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                        ON DELETE CASCADE,
                    UNIQUE(project_id, sha256)
                );

                CREATE INDEX IF NOT EXISTS idx_sources_project
                    ON sources(project_id, created_at_utc);

                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    progress INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    error TEXT,
                    mode TEXT NOT NULL,
                    fail_on_warning INTEGER NOT NULL DEFAULT 0,
                    quality_passed INTEGER,
                    metrics_json TEXT NOT NULL DEFAULT '{}',
                    downloads_json TEXT NOT NULL DEFAULT '{}',
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    created_at_utc TEXT NOT NULL,
                    updated_at_utc TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                        ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_project
                    ON jobs(project_id, created_at_utc DESC);

                CREATE TABLE IF NOT EXISTS artifacts (
                    job_id TEXT NOT NULL,
                    artifact_name TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    download_name TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    created_at_utc TEXT NOT NULL,
                    PRIMARY KEY(job_id, artifact_name),
                    FOREIGN KEY(job_id) REFERENCES jobs(job_id)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS cache_entries (
                    cache_key TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    created_at_utc TEXT NOT NULL,
                    last_accessed_at_utc TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_cache_category
                    ON cache_entries(category, last_accessed_at_utc);

                CREATE TABLE IF NOT EXISTS review_versions (
                    project_id TEXT NOT NULL,
                    version_number INTEGER NOT NULL,
                    json_path TEXT NOT NULL,
                    change_summary TEXT NOT NULL,
                    created_at_utc TEXT NOT NULL,
                    PRIMARY KEY(project_id, version_number),
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS studio_figures (
                    figure_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    page_number INTEGER NOT NULL,
                    clip_norm_json TEXT NOT NULL,
                    render_dpi INTEGER NOT NULL,
                    image_path TEXT NOT NULL,
                    caption TEXT NOT NULL,
                    source_note TEXT NOT NULL,
                    alt_text TEXT,
                    interpretation_json TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL,
                    created_at_utc TEXT NOT NULL,
                    updated_at_utc TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                        ON DELETE CASCADE,
                    FOREIGN KEY(source_id) REFERENCES sources(source_id)
                        ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_studio_figures_project
                    ON studio_figures(project_id, created_at_utc);

                CREATE TABLE IF NOT EXISTS claim_provenance (
                    project_id TEXT NOT NULL,
                    claim_id TEXT NOT NULL,
                    section_title TEXT NOT NULL,
                    claim_text TEXT NOT NULL,
                    source_links_json TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL,
                    reviewer_note TEXT,
                    reviewed_at_utc TEXT,
                    PRIMARY KEY(project_id, claim_id),
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS section_approvals (
                    project_id TEXT NOT NULL,
                    section_index INTEGER NOT NULL,
                    section_title TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reviewer_note TEXT,
                    reviewed_at_utc TEXT,
                    PRIMARY KEY(project_id, section_index),
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS release_audits (
                    audit_id TEXT PRIMARY KEY,
                    app_version TEXT NOT NULL,
                    passed INTEGER NOT NULL,
                    error_count INTEGER NOT NULL,
                    warning_count INTEGER NOT NULL,
                    report_json TEXT NOT NULL,
                    created_at_utc TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_release_audits_created
                    ON release_audits(created_at_utc DESC);
                """
            )
            connection.execute(
                """
                INSERT INTO app_meta(key, value)
                VALUES('schema_version', ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
                """,
                (str(SCHEMA_VERSION),),
            )
        finally:
            connection.close()

    def mark_active_jobs_interrupted(self) -> int:
        with self.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE jobs
                SET status='interrupted',
                    stage='interrupted',
                    progress=100,
                    message='Backend restarted before the job completed.',
                    updated_at_utc=strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                WHERE status IN ('queued', 'running')
                """
            )
            return int(cursor.rowcount)
