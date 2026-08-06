"""Audit a generated DOCX or ReviewSpec JSON with the RC3 language gate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from docx import Document

from schemas.review_schema import ReviewSpec
from services.language_integrity_service import (
    TextFieldRef,
    build_report,
    review_spec_refs,
)


def _docx_refs(path: Path) -> list[TextFieldRef]:
    document = Document(path)
    refs: list[TextFieldRef] = []

    in_references = False
    for index, paragraph in enumerate(document.paragraphs):
        text = paragraph.text.strip()
        if not text:
            continue
        if text.casefold() == "tài liệu tham khảo".casefold():
            in_references = True
            continue
        if in_references:
            continue
        style_name = (paragraph.style.name or "").lower()
        kind = "heading" if (
            style_name.startswith("heading")
            or style_name in {"title", "subtitle"}
        ) else "body"
        refs.append(
            TextFieldRef(
                path=f"docx.paragraphs[{index}]",
                kind=kind,
                text=text,
                setter=lambda _: None,
            )
        )

    for table_index, table in enumerate(document.tables):
        for row_index, row in enumerate(table.rows):
            for cell_index, cell in enumerate(row.cells):
                text = cell.text.strip()
                if not text:
                    continue
                refs.append(
                    TextFieldRef(
                        path=(
                            f"docx.tables[{table_index}]"
                            f".rows[{row_index}].cells[{cell_index}]"
                        ),
                        kind="heading" if row_index == 0 else "body",
                        text=text,
                        setter=lambda _: None,
                    )
                )
    return refs


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--language", default="vi")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()

    path = args.path.expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(path)

    if path.suffix.lower() == ".docx":
        refs = _docx_refs(path)
    elif path.suffix.lower() == ".json":
        spec = ReviewSpec.model_validate_json(
            path.read_text(encoding="utf-8-sig")
        )
        refs = review_spec_refs(spec)
    else:
        raise ValueError("Only .docx and ReviewSpec .json are supported.")

    report = build_report(refs, requested_language=args.language)
    rendered = report.model_dump_json(indent=2)
    print(rendered)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(rendered, encoding="utf-8")
    return 0 if report.status == "PASSED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
