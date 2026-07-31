# Stable-release metadata and compatibility tests.

from pathlib import Path

from core.app_version import (
    APP_VERSION,
    PROCESSING_VERSION,
    RELEASE_CHANNEL,
)


def test_stable_release_metadata():
    assert APP_VERSION == "1.0.0"
    assert RELEASE_CHANNEL == "stable"
    assert PROCESSING_VERSION == "v1.0"


def test_stable_pwa_cache_name():
    service_worker = Path("web_pwa/service-worker.js").read_text(
        encoding="utf-8"
    )

    assert (
        'const CACHE_NAME = "medical-review-shell-v1.0.0";'
        in service_worker
    )
    assert "medical-review-shell-v1.0.0-rc.1" not in service_worker


def test_stable_user_facing_files_have_no_rc_marker():
    files = (
        "core/app_version.py",
        "api/main.py",
        "run_pwa.py",
        "web_pwa/index.html",
        "web_pwa/service-worker.js",
        "README.md",
    )

    for relative in files:
        text = Path(relative).read_text(encoding="utf-8")
        assert "1.0.0-rc.1" not in text
        assert "v1.0 RC1" not in text
        assert "release candidate" not in text.lower()


def test_windows_start_script_uses_compatible_rng():
    script = Path("scripts/start_app.ps1").read_text(encoding="utf-8")

    assert "RandomNumberGenerator]::Fill" not in script
    assert "RandomNumberGenerator]::Create()" in script
    assert "$Rng.GetBytes($Bytes)" in script
    assert "$Rng.Dispose()" in script
