"""Command-line entry point for Medical Review App v0.1."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from renderer.docx_renderer import load_review_spec, render_review


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_INPUT = BASE_DIR / "samples" / "review_sample.json"
DEFAULT_OUTPUT = BASE_DIR / "outputs" / "review_sample.docx"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a DOCX file from a validated ReviewSpec JSON file."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
        help="Path to ReviewSpec JSON.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Output DOCX path.",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate JSON without creating a DOCX file.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    input_path = args.input.resolve()
    output_path = args.output.resolve()

    try:
        if not input_path.exists():
            raise FileNotFoundError(f"Input JSON not found: {input_path}")

        spec = load_review_spec(input_path)
        if args.validate_only:
            print(f"ReviewSpec is valid: {input_path}")
            return 0

        created_path, warnings = render_review(
            spec=spec,
            output_path=output_path,
            asset_base_dir=input_path.parent,
        )
        print("Medical Review App v0.1")
        print(f"DOCX created: {created_path}")
        print(f"Warnings: {len(warnings)}")
        for warning in warnings:
            print(f"- {warning}")
        print("Open the file in Microsoft Word and update the table of contents if needed.")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
