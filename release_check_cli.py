"""Run v1.0 release diagnostics from PowerShell or CI."""

from __future__ import annotations

import argparse
from pathlib import Path

from services.release_diagnostics import run_release_diagnostics


PROJECT_ROOT = Path(__file__).resolve().parent


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run privacy-safe release diagnostics."
    )
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--no-persist", action="store_true")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    report = run_release_diagnostics(
        PROJECT_ROOT,
        strict=args.strict,
        persist=not args.no_persist,
    )

    if args.json:
        print(report.model_dump_json(indent=2))
    else:
        print(f"Medical Review App {report.app_version}")
        print(f"Release channel: {report.release_channel}")
        print(f"Passed: {report.passed}")
        print(
            f"Issues: errors={report.error_count}, "
            f"warnings={report.warning_count}"
        )
        for item in report.checks:
            print(f"- {item.status.upper()} {item.code}: {item.message}")

    return 0 if report.passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
