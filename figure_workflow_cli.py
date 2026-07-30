"""CLI for Medical Review App v0.4 Figure Workflow."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from renderer.docx_renderer import render_review
from services.figure_extractor import scan_pdf_figures
from services.figure_manifest_service import (
    add_manual_crop,
    build_selected_figure_review,
    export_figure_block_json,
    load_figure_manifest,
    update_candidate_status,
)
from services.workspace_manager import create_workspace


BASE_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = BASE_DIR / "workspace"


def _parse_numbers(value: str, expected: int = 4) -> list[float]:
    try:
        numbers = [float(item.strip()) for item in value.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "Coordinates must be comma-separated numbers."
        ) from exc

    if len(numbers) != expected:
        raise argparse.ArgumentTypeError(
            f"Expected {expected} comma-separated numbers."
        )
    return numbers


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Discover, crop, select, and insert traceable PDF figures into DOCX."
        )
    )
    commands = parser.add_subparsers(dest="command", required=True)

    scan = commands.add_parser("scan", help="Scan a PDF for figure candidates.")
    scan.add_argument("--pdf", type=Path, required=True)
    scan.add_argument("--output-dir", type=Path, default=None)
    scan.add_argument("--no-page-previews", action="store_true")
    scan.add_argument("--page-dpi", type=int, default=120)
    scan.add_argument("--candidate-dpi", type=int, default=200)
    scan.add_argument("--min-area-ratio", type=float, default=0.01)
    scan.add_argument("--min-pixel-width", type=int, default=100)
    scan.add_argument("--min-pixel-height", type=int, default=70)

    list_command = commands.add_parser("list", help="List figure candidates.")
    list_command.add_argument("--manifest", type=Path, required=True)

    crop = commands.add_parser("crop", help="Add a manual crop candidate.")
    crop.add_argument("--manifest", type=Path, required=True)
    crop.add_argument("--page", type=int, required=True)
    crop_group = crop.add_mutually_exclusive_group(required=True)
    crop_group.add_argument(
        "--bbox",
        type=_parse_numbers,
        help="PDF points: x0,y0,x1,y1.",
    )
    crop_group.add_argument(
        "--bbox-rel",
        type=_parse_numbers,
        help="Relative 0..1 values: x0,y0,x1,y1.",
    )
    crop.add_argument("--caption", default=None)
    crop.add_argument("--source-note", default=None)
    crop.add_argument("--alt-text", default=None)
    crop.add_argument("--dpi", type=int, default=220)

    select = commands.add_parser("select", help="Select a candidate.")
    select.add_argument("--manifest", type=Path, required=True)
    select.add_argument("--figure-id", required=True)
    select.add_argument("--caption", default=None)
    select.add_argument("--source-note", default=None)
    select.add_argument("--alt-text", default=None)

    reject = commands.add_parser("reject", help="Reject a candidate.")
    reject.add_argument("--manifest", type=Path, required=True)
    reject.add_argument("--figure-id", required=True)

    export = commands.add_parser(
        "export-block",
        help="Export a selected FigureBlock JSON snippet.",
    )
    export.add_argument("--manifest", type=Path, required=True)
    export.add_argument("--figure-id", required=True)
    export.add_argument("--output-json", type=Path, required=True)

    build_docx = commands.add_parser(
        "build-docx",
        help="Create a QA DOCX containing selected figures.",
    )
    build_docx.add_argument("--manifest", type=Path, required=True)
    build_docx.add_argument("--output-docx", type=Path, required=True)
    build_docx.add_argument("--title", default="Kiểm tra hình minh họa")
    build_docx.add_argument("--all", action="store_true")

    return parser


def _run_scan(args: argparse.Namespace) -> int:
    output_dir = (
        args.output_dir.expanduser().resolve()
        if args.output_dir is not None
        else create_workspace(
            WORKSPACE_ROOT,
            source_name=args.pdf.name,
            suffix="figure_workflow",
        )
    )
    manifest, manifest_path = scan_pdf_figures(
        args.pdf,
        output_dir,
        render_page_previews=not args.no_page_previews,
        page_dpi=args.page_dpi,
        candidate_dpi=args.candidate_dpi,
        min_area_ratio=args.min_area_ratio,
        min_pixel_width=args.min_pixel_width,
        min_pixel_height=args.min_pixel_height,
    )

    print("Medical Review App v0.4 - Figure Workflow")
    print(f"Source: {manifest.source_path}")
    print(f"Pages: {manifest.page_count}")
    print(f"Page previews: {len(manifest.page_previews)}")
    print(f"Figure candidates: {len(manifest.candidates)}")
    print(f"Manifest: {manifest_path}")
    print(f"Warnings: {len(manifest.warnings)}")
    for warning in manifest.warnings:
        print(f"- {warning}")
    return 0


def _run_list(args: argparse.Namespace) -> int:
    manifest = load_figure_manifest(args.manifest)
    print(f"Source: {manifest.source_file}")
    print(f"Candidates: {len(manifest.candidates)}")
    for candidate in manifest.candidates:
        caption = candidate.caption or candidate.suggested_caption or "(chưa có caption)"
        print(
            f"{candidate.figure_id} | page={candidate.page_number} | "
            f"kind={candidate.kind} | status={candidate.status} | "
            f"area={candidate.area_ratio:.3f} | {caption}"
        )
    return 0


def main() -> int:
    args = build_parser().parse_args()

    try:
        if args.command == "scan":
            return _run_scan(args)
        if args.command == "list":
            return _run_list(args)
        if args.command == "crop":
            candidate = add_manual_crop(
                args.manifest,
                page_number=args.page,
                bbox_points=args.bbox,
                bbox_relative=args.bbox_rel,
                caption=args.caption,
                source_note=args.source_note,
                alt_text=args.alt_text,
                dpi=args.dpi,
            )
            print(f"Manual candidate created: {candidate.figure_id}")
            print(f"Image: {candidate.image_path}")
            return 0
        if args.command == "select":
            candidate = update_candidate_status(
                args.manifest,
                args.figure_id,
                status="selected",
                caption=args.caption,
                source_note=args.source_note,
                alt_text=args.alt_text,
            )
            print(f"Selected: {candidate.figure_id}")
            print(f"Caption: {candidate.caption}")
            return 0
        if args.command == "reject":
            candidate = update_candidate_status(
                args.manifest,
                args.figure_id,
                status="rejected",
            )
            print(f"Rejected: {candidate.figure_id}")
            return 0
        if args.command == "export-block":
            output = export_figure_block_json(
                args.manifest,
                args.figure_id,
                args.output_json,
            )
            print(f"FigureBlock JSON: {output}")
            return 0
        if args.command == "build-docx":
            manifest_path = args.manifest.expanduser().resolve()
            spec = build_selected_figure_review(
                manifest_path,
                title=args.title,
                include_all=args.all,
            )
            created_path, warnings = render_review(
                spec=spec,
                output_path=args.output_docx.expanduser().resolve(),
                asset_base_dir=manifest_path.parent,
            )
            print(f"DOCX created: {created_path}")
            print(f"Warnings: {len(warnings)}")
            for warning in warnings:
                print(f"- {warning}")
            return 0

        raise RuntimeError(f"Unsupported command: {args.command}")
    except Exception as exc:
        print(f"Figure workflow failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
