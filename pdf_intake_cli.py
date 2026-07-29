"""Command-line interface for Medical Review App PDF Intake v0.2."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from services.pdf_parser import inspect_pdf
from services.workspace_manager import create_workspace


BASE_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = BASE_DIR / "workspace"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Inspect a PDF, extract page text and metadata, classify pages, "
            "and optionally render thumbnails."
        )
    )
    parser.add_argument("pdf", type=Path, help="Path to the source PDF.")
    parser.add_argument(
        "--thumbnails",
        action="store_true",
        help="Render PNG thumbnails.",
    )
    parser.add_argument(
        "--max-thumbnails",
        type=int,
        default=20,
        help="Maximum number of thumbnails. Default: 20.",
    )
    parser.add_argument(
        "--thumbnail-zoom",
        type=float,
        default=0.35,
        help="PyMuPDF thumbnail zoom. Default: 0.35.",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=None,
        help="Optional JSON output path.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()

    try:
        workspace = create_workspace(
            base_dir=WORKSPACE_ROOT,
            source_name=args.pdf.name,
            suffix="pdf_intake",
        )

        thumbnail_dir = workspace / "thumbnails"
        output_json = (
            args.output_json.expanduser().resolve()
            if args.output_json is not None
            else workspace / "inspection_report.json"
        )

        report = inspect_pdf(
            args.pdf,
            render_thumbnails=args.thumbnails,
            thumbnail_dir=thumbnail_dir,
            max_thumbnail_pages=args.max_thumbnails,
            thumbnail_zoom=args.thumbnail_zoom,
        )
        report.to_json_file(output_json)

        print("Medical Review App v0.2 - PDF Intake")
        print(f"Source: {report.metadata.source_path}")
        print(f"SHA-256: {report.metadata.sha256}")
        print(f"Pages: {report.metadata.page_count}")
        print(f"Document kind: {report.document_kind}")
        print(f"Text pages: {report.text_page_count}")
        print(f"Scanned pages: {report.scanned_page_count}")
        print(f"Mixed pages: {report.mixed_page_count}")
        print(f"Empty pages: {report.empty_page_count}")
        print(
            "Extracted non-whitespace characters: "
            f"{report.total_text_character_count}"
        )
        print(f"JSON report: {output_json}")

        if args.thumbnails:
            print(f"Thumbnail directory: {thumbnail_dir}")

        if report.warnings:
            print("Warnings:")
            for warning in report.warnings:
                print(f"- {warning}")
        else:
            print("Warnings: 0")

        return 0
    except Exception as exc:
        print(f"PDF Intake failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
