"""CLI for Medical Review App v0.3 Structured AI Synthesis."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from core.ai_settings import AISettings
from renderer.docx_renderer import render_review
from schemas.synthesis_request_schema import SynthesisRequest
from services.gemini_client import (
    GeminiStructuredClient,
    MockStructuredClient,
)
from services.synthesis_service import (
    SynthesisService,
    load_pdf_inspection_report,
)
from services.workspace_manager import create_workspace


BASE_DIR = Path(__file__).resolve().parent
PROMPT_DIR = BASE_DIR / "prompts"
WORKSPACE_ROOT = BASE_DIR / "workspace"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Create validated ReviewSpec JSON from a PDF inspection report."
        )
    )
    parser.add_argument(
        "--report",
        type=Path,
        required=True,
        help="Path to inspection_report.json created by PDF Intake v0.2.",
    )
    parser.add_argument(
        "--topic",
        required=True,
        help="Medical review topic.",
    )
    parser.add_argument(
        "--audience",
        default="Bác sĩ và nhân viên y tế",
    )
    parser.add_argument(
        "--language",
        default="vi",
    )
    parser.add_argument(
        "--detail-level",
        default="chuyên sâu",
    )

    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--mock",
        action="store_true",
        help="Use deterministic offline mock output.",
    )
    mode.add_argument(
        "--live",
        action="store_true",
        help="Call Gemini API using GEMINI_API_KEY from .env.",
    )

    parser.add_argument(
        "--output-json",
        type=Path,
        default=None,
        help="Optional ReviewSpec JSON output path.",
    )
    parser.add_argument(
        "--output-docx",
        type=Path,
        default=None,
        help="Optionally render a DOCX after synthesis.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    settings = AISettings.from_environment()

    use_mock = args.mock or (not args.live and settings.mock_ai)
    client = None

    try:
        report = load_pdf_inspection_report(args.report)
        request = SynthesisRequest(
            topic=args.topic,
            audience=args.audience,
            language=args.language,
            detail_level=args.detail_level,
            max_chunk_chars=settings.max_chunk_chars,
            max_chunks=settings.max_chunks,
        )

        workspace = create_workspace(
            WORKSPACE_ROOT,
            source_name=report.metadata.file_name,
            suffix="structured_synthesis",
        )
        output_json = (
            args.output_json.expanduser().resolve()
            if args.output_json is not None
            else workspace / "review_spec.json"
        )

        if use_mock:
            client = MockStructuredClient()
            mode_name = "mock"
        else:
            client = GeminiStructuredClient(
                api_key=settings.require_api_key(),
                model=settings.model,
            )
            mode_name = f"live:{settings.model}"

        service = SynthesisService(
            client=client,
            prompt_dir=PROMPT_DIR,
            temperature=settings.temperature,
        )
        summaries, truncated = service.summarize_chunks(report, request)
        generated = service.synthesize_review(
            report=report,
            request=request,
            summaries=summaries,
            chunks_truncated=truncated,
        )
        review_spec = generated.to_review_spec()

        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(
            review_spec.model_dump_json(indent=2),
            encoding="utf-8",
        )

        print("Medical Review App v0.3 - Structured Synthesis")
        print(f"Mode: {mode_name}")
        print(f"Source: {report.metadata.file_name}")
        print(f"Chunk summaries: {len(summaries)}")
        print(f"ReviewSpec JSON: {output_json}")
        print(f"Warnings: {len(generated.warnings)}")

        for warning in generated.warnings:
            print(f"- {warning}")

        if args.output_docx is not None:
            output_docx = args.output_docx.expanduser().resolve()
            created_path, render_warnings = render_review(
                spec=review_spec,
                output_path=output_docx,
                asset_base_dir=output_json.parent,
            )
            print(f"DOCX created: {created_path}")

            for warning in render_warnings:
                print(f"- DOCX warning: {warning}")

        return 0
    except Exception as exc:
        print(f"Structured synthesis failed: {exc}", file=sys.stderr)
        return 1
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    raise SystemExit(main())
