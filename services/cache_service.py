"""Content-addressed local JSON cache for intake and AI summaries."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from core.app_version import PROCESSING_VERSION
from storage.database import Database
from storage.repository import utc_now


PROMPT_VERSION = "v1.1-rc3"


class CacheService:
    """Store validated JSON payloads under deterministic keys."""

    def __init__(self, root: str | Path, database: Database) -> None:
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.database = database

    @staticmethod
    def build_key(category: str, payload: dict[str, Any]) -> str:
        canonical = json.dumps(
            {"category": category, **payload},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()

    def _path(self, category: str, cache_key: str) -> Path:
        safe_category = "".join(
            character
            for character in category.lower()
            if character.isalnum() or character in {"-", "_"}
        ) or "general"
        return self.root / safe_category / f"{cache_key}.json"

    def load_json(self, category: str, cache_key: str) -> object | None:
        connection = self.database.connect()

        try:
            row = connection.execute(
                """
                SELECT file_path, payload_sha256
                FROM cache_entries
                WHERE cache_key=? AND category=?
                """,
                (cache_key, category),
            ).fetchone()
        finally:
            connection.close()

        if not row:
            return None

        path = Path(row["file_path"])

        if not path.exists() or not path.is_file():
            self.delete(cache_key)
            return None

        raw = path.read_bytes()
        actual = hashlib.sha256(raw).hexdigest()

        if actual != row["payload_sha256"]:
            self.delete(cache_key)
            return None

        with self.database.transaction() as connection:
            connection.execute(
                """
                UPDATE cache_entries
                SET last_accessed_at_utc=?
                WHERE cache_key=?
                """,
                (utc_now(), cache_key),
            )

        return json.loads(raw.decode("utf-8"))

    def save_json(
        self,
        category: str,
        cache_key: str,
        payload: object,
    ) -> Path:
        path = self._path(category, cache_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(
            payload,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        ).encode("utf-8")
        payload_sha256 = hashlib.sha256(raw).hexdigest()
        temporary = path.with_suffix(".tmp")
        temporary.write_bytes(raw)
        temporary.replace(path)
        now = utc_now()

        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO cache_entries(
                    cache_key, category, file_path, payload_sha256,
                    created_at_utc, last_accessed_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    category=excluded.category,
                    file_path=excluded.file_path,
                    payload_sha256=excluded.payload_sha256,
                    last_accessed_at_utc=excluded.last_accessed_at_utc
                """,
                (
                    cache_key,
                    category,
                    str(path),
                    payload_sha256,
                    now,
                    now,
                ),
            )

        return path

    def delete(self, cache_key: str) -> None:
        connection = self.database.connect()

        try:
            row = connection.execute(
                "SELECT file_path FROM cache_entries WHERE cache_key=?",
                (cache_key,),
            ).fetchone()
        finally:
            connection.close()

        if row:
            Path(row["file_path"]).unlink(missing_ok=True)

        with self.database.transaction() as connection:
            connection.execute(
                "DELETE FROM cache_entries WHERE cache_key=?",
                (cache_key,),
            )
