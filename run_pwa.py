"""Run Medical Review App locally or in protected LAN mode."""

from __future__ import annotations

import argparse
import atexit
import os
from pathlib import Path

import uvicorn

from core.app_version import APP_VERSION, RELEASE_CHANNEL


PROJECT_ROOT = Path(__file__).resolve().parent
RUNTIME_DIR = PROJECT_ROOT / ".runtime"
PID_FILE = RUNTIME_DIR / "app.pid"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run Medical Review App PWA.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--lan",
        action="store_true",
        help="Bind to 0.0.0.0 and require MEDREVIEW_ACCESS_TOKEN.",
    )
    parser.add_argument("--reload", action="store_true")
    return parser


def _remove_pid_file() -> None:
    try:
        if PID_FILE.exists() and PID_FILE.read_text().strip() == str(os.getpid()):
            PID_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def main() -> int:
    args = build_parser().parse_args()
    host = "0.0.0.0" if args.lan else args.host
    non_loopback = host not in {"127.0.0.1", "localhost", "::1"}

    if not 1 <= args.port <= 65535:
        raise SystemExit("Port must be between 1 and 65535.")

    if non_loopback:
        token = os.getenv("MEDREVIEW_ACCESS_TOKEN", "")
        if len(token) < 16:
            raise SystemExit(
                "LAN mode requires MEDREVIEW_ACCESS_TOKEN with at least "
                "16 characters. Use scripts\\start_app.ps1 -Lan to generate "
                "a temporary token."
            )
        os.environ["MEDREVIEW_REQUIRE_TOKEN"] = "true"
    else:
        os.environ["MEDREVIEW_REQUIRE_TOKEN"] = "false"

    os.environ["MEDREVIEW_HOST"] = host
    os.environ["MEDREVIEW_PORT"] = str(args.port)
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    atexit.register(_remove_pid_file)

    print(f"Medical Review App {APP_VERSION} {RELEASE_CHANNEL}")
    print(f"Listening on http://{host}:{args.port}")
    if non_loopback:
        print("Protected LAN mode is enabled. Do not expose this port to the Internet.")

    uvicorn.run(
        "api.main:app",
        host=host,
        port=args.port,
        reload=args.reload,
        access_log=False,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
