"""Release-candidate diagnostics for the local-first distribution."""

from __future__ import annotations

import importlib
import json
import os
import sqlite3
import sys
from pathlib import Path
from uuid import uuid4

from core.app_version import (
    APP_VERSION,
    MIN_SUPPORTED_PYTHON,
    RELEASE_CHANNEL,
)
from core.runtime_settings import RuntimeSettings
from schemas.release_schema import DiagnosticCheck, ReleaseDiagnosticReport
from storage.database import Database, SCHEMA_VERSION


_REQUIRED_FILES = (
    "README.md",
    "PRIVACY.md",
    "SECURITY.md",
    "LIMITATIONS.md",
    "DATA_RETENTION.md",
    "INSTALL_WINDOWS.md",
    "ANDROID_PWA.md",
    "USER_GUIDE.md",
    "CHANGELOG.md",
    "web_pwa/index.html",
    "web_pwa/app.js",
    "web_pwa/service-worker.js",
    "web_pwa/manifest.webmanifest",
)

_REQUIRED_IMPORTS = (
    "fastapi",
    "uvicorn",
    "fitz",
    "docx",
    "pydantic",
    "PIL",
)


def _check(code: str, status: str, message: str) -> DiagnosticCheck:
    return DiagnosticCheck(code=code, status=status, message=message)


def _check_writable(path: Path) -> bool:
    path.mkdir(parents=True, exist_ok=True)
    probe = path / f".write_probe_{uuid4().hex}"
    try:
        probe.write_text("ok", encoding="utf-8")
        return True
    finally:
        probe.unlink(missing_ok=True)


def run_release_diagnostics(
    project_root: str | Path,
    *,
    strict: bool = False,
    persist: bool = True,
) -> ReleaseDiagnosticReport:
    root = Path(project_root).expanduser().resolve()
    checks: list[DiagnosticCheck] = []

    python_ok = sys.version_info[:2] >= MIN_SUPPORTED_PYTHON
    checks.append(
        _check(
            "REL-PYTHON-001",
            "pass" if python_ok else "error",
            (
                f"Python {sys.version_info.major}.{sys.version_info.minor} "
                f"(minimum {MIN_SUPPORTED_PYTHON[0]}.{MIN_SUPPORTED_PYTHON[1]})."
            ),
        )
    )

    for module_name in _REQUIRED_IMPORTS:
        try:
            importlib.import_module(module_name)
            checks.append(
                _check(
                    f"REL-IMPORT-{module_name.upper().replace('.', '-')}",
                    "pass",
                    f"Dependency import available: {module_name}.",
                )
            )
        except Exception:
            checks.append(
                _check(
                    f"REL-IMPORT-{module_name.upper().replace('.', '-')}",
                    "error",
                    f"Dependency import failed: {module_name}.",
                )
            )

    for relative in _REQUIRED_FILES:
        exists = (root / relative).is_file()
        checks.append(
            _check(
                "REL-FILE-001",
                "pass" if exists else "error",
                f"Required release file {'found' if exists else 'missing'}: {relative}.",
            )
        )

    for relative in ("data", "workspace", "logs", ".runtime"):
        try:
            writable = _check_writable(root / relative)
        except OSError:
            writable = False
        checks.append(
            _check(
                "REL-WRITE-001",
                "pass" if writable else "error",
                f"Runtime directory {'writable' if writable else 'not writable'}: {relative}.",
            )
        )

    database = Database(root / "data" / "medical_review.db")
    try:
        database.initialize()
        with database.connect() as connection:
            row = connection.execute(
                "SELECT value FROM app_meta WHERE key=?",
                ("schema_version",),
            ).fetchone()
        actual_schema = int(row[0]) if row else 0
        schema_ok = actual_schema == SCHEMA_VERSION
        checks.append(
            _check(
                "REL-DB-001",
                "pass" if schema_ok else "error",
                f"SQLite schema version {actual_schema}; expected {SCHEMA_VERSION}.",
            )
        )
    except (OSError, sqlite3.Error, ValueError):
        checks.append(
            _check(
                "REL-DB-001",
                "error",
                "SQLite initialization or schema verification failed.",
            )
        )

    gitignore = root / ".gitignore"
    ignored_text = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
    required_ignores = (".env", "workspace/", "data/", "logs/", ".runtime/")
    missing_ignores = [item for item in required_ignores if item not in ignored_text]
    checks.append(
        _check(
            "REL-GITIGNORE-001",
            "pass" if not missing_ignores else "error",
            (
                "Runtime and secret paths are ignored by Git."
                if not missing_ignores
                else "Missing Git ignore entries: " + ", ".join(missing_ignores)
            ),
        )
    )

    env_example = root / ".env.example"
    exposed_example_key = False
    if env_example.exists():
        for line in env_example.read_text(encoding="utf-8").splitlines():
            if line.startswith("GEMINI_API_KEY=") and line.split("=", 1)[1].strip():
                exposed_example_key = True
                break
    checks.append(
        _check(
            "REL-SECRET-001",
            "error" if exposed_example_key else "pass",
            (
                ".env.example contains a non-empty Gemini API key."
                if exposed_example_key
                else ".env.example does not contain a real Gemini API key."
            ),
        )
    )

    try:
        runtime = RuntimeSettings.from_environment()
        runtime_status = "pass"
        runtime_message = (
            "Runtime access settings are valid; protected LAN mode is enabled."
            if runtime.require_access_token
            else "Runtime access settings are valid for loopback-only mode."
        )
    except ValueError:
        runtime_status = "error"
        runtime_message = "Runtime access settings are unsafe or invalid."
    checks.append(_check("REL-ACCESS-001", runtime_status, runtime_message))

    error_count = sum(item.status == "error" for item in checks)
    warning_count = sum(item.status == "warning" for item in checks)
    passed = error_count == 0 and (warning_count == 0 if strict else True)
    report = ReleaseDiagnosticReport(
        app_version=APP_VERSION,
        release_channel=RELEASE_CHANNEL,
        passed=passed,
        strict=strict,
        error_count=error_count,
        warning_count=warning_count,
        checks=checks,
    )

    if persist:
        try:
            database.initialize()
            with database.transaction() as connection:
                connection.execute(
                    """
                    INSERT INTO release_audits(
                        audit_id, app_version, passed, error_count,
                        warning_count, report_json, created_at_utc
                    ) VALUES(
                        ?, ?, ?, ?, ?, ?,
                        strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                    )
                    """,
                    (
                        uuid4().hex,
                        APP_VERSION,
                        int(report.passed),
                        report.error_count,
                        report.warning_count,
                        json.dumps(report.model_dump(), ensure_ascii=False),
                    ),
                )
        except Exception:
            # Diagnostics must still be usable when persistence itself is broken.
            pass

    return report
