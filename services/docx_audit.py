"""Content-free structural audit for generated DOCX files."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT

from schemas.release_schema import DocxAuditManifest


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def audit_docx(path: str | Path) -> DocxAuditManifest:
    target = Path(path).expanduser().resolve()
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(f"DOCX not found: {target}")
    if target.suffix.lower() != ".docx":
        raise ValueError("DOCX audit requires a .docx file.")

    zip_integrity_ok = False
    with zipfile.ZipFile(target) as archive:
        zip_integrity_ok = archive.testzip() is None

    document = Document(target)
    paragraphs = list(document.paragraphs)
    heading_count = sum(
        bool(paragraph.style)
        and str(paragraph.style.name).lower().startswith("heading")
        for paragraph in paragraphs
    )
    image_relationship_count = sum(
        relationship.reltype == RT.IMAGE
        for relationship in document.part.rels.values()
    )
    manifest = DocxAuditManifest(
        path=str(target),
        sha256=_sha256(target),
        file_size_bytes=target.stat().st_size,
        zip_integrity_ok=zip_integrity_ok,
        opened_with_python_docx=True,
        paragraph_count=len(paragraphs),
        heading_count=heading_count,
        table_count=len(document.tables),
        inline_shape_count=len(document.inline_shapes),
        section_count=len(document.sections),
        image_relationship_count=image_relationship_count,
        passed=zip_integrity_ok and len(document.sections) >= 1,
    )
    return manifest
