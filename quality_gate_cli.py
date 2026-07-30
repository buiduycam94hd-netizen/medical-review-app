"""CLI for Medical Review App v0.5 Clinical Quality Gate."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from services.clinical_quality_gate import (
    load_review_spec,
    load_source_report,
    run_quality_gate,
)


BASE_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = BASE_DIR / "workspace"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run deterministic clinical quality checks against a ReviewSpec "
            "and its PDF inspection report."
        )
    )
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--source-report", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, default=None)
    parser.add_argument("--asset-base-dir", type=Path, default=None)
    parser.add_argument("--minimum-source-score", type=float, default=0.16)
    parser.add_argument("--minimum-coverage-ratio", type=float, default=0.70)
    parser.add_argument("--fail-on-warning", action="store_true")
    return parser


def main() -> int:
    args = build_parser().parse_args()

    try:
        review = load_review_spec(args.review)
        source_report = load_source_report(args.source_report)
        output_json = (
            args.output_json.expanduser().resolve()
            if args.output_json is not None
            else WORKSPACE_ROOT / "quality_gate_report.json"
        )

        report = run_quality_gate(
            review,
            source_report,
            asset_base_dir=args.asset_base_dir,
            minimum_source_score=args.minimum_source_score,
            minimum_coverage_ratio=args.minimum_coverage_ratio,
            fail_on_warning=args.fail_on_warning,
        )

        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(
            report.model_dump_json(indent=2),
            encoding="utf-8",
        )

        print("Medical Review App v0.5 - Clinical Quality Gate")
        print(f"Review: {review.title}")
        print(f"Source: {source_report.metadata.file_name}")
        print(f"Passed: {report.passed}")
        print(
            "Coverage: "
            f"{report.metrics.traceable_claims}/"
            f"{report.metrics.total_claims} "
            f"({report.metrics.source_coverage_ratio:.1%})"
        )
        print(
            "Numeric support: "
            f"{report.metrics.fully_supported_numeric_claims}/"
            f"{report.metrics.numeric_claims} "
            f"({report.metrics.numeric_support_ratio:.1%})"
        )
        print(
            "Issues: "
            f"errors={report.metrics.error_count}, "
            f"warnings={report.metrics.warning_count}, "
            f"info={report.metrics.info_count}"
        )
        print(f"Report: {output_json}")

        for issue in report.issues:
            location = (
                f" [{issue.section_title}]"
                if issue.section_title
                else ""
            )
            print(
                f"- {issue.severity.upper()} {issue.code}"
                f"{location}: {issue.message}"
            )

        return 0 if report.passed else 2
    except Exception as exc:
        print(f"Quality gate failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
