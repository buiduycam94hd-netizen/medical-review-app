"""Privacy-safe structured logging without document or prompt content."""

from __future__ import annotations

import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any


LOGGER_NAME = "medical_review"
_ALLOWED_FIELDS = {
    "app_version",
    "request_id",
    "method",
    "path",
    "status_code",
    "duration_ms",
    "client_host",
    "event",
    "exception_type",
    "project_id",
    "job_id",
    "stage",
    "file_size_bytes",
    "page_count",
    "source_count",
    "passed",
    "error_count",
    "warning_count",
}


class JsonLineFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "level": record.levelname,
            "logger": record.name,
            "event": getattr(record, "safe_event", record.getMessage()),
        }
        fields = getattr(record, "safe_fields", {})
        payload.update(
            {
                key: value
                for key, value in fields.items()
                if key in _ALLOWED_FIELDS and value is not None
            }
        )
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def configure_safe_logging(
    log_dir: str | Path,
    *,
    level: str = "INFO",
) -> logging.Logger:
    target_dir = Path(log_dir).expanduser().resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False

    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    handler = RotatingFileHandler(
        target_dir / "app.jsonl",
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setFormatter(JsonLineFormatter())
    logger.addHandler(handler)
    return logger


def safe_log_event(
    event: str,
    *,
    level: int = logging.INFO,
    **fields: Any,
) -> None:
    logger = logging.getLogger(LOGGER_NAME)
    logger.log(
        level,
        event,
        extra={
            "safe_event": event,
            "safe_fields": fields,
        },
    )
