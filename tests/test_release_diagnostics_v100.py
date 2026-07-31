from pathlib import Path
import shutil

from services.release_diagnostics import run_release_diagnostics


def test_release_diagnostics_passes_on_project_copy(tmp_path):
    source_root = Path(__file__).resolve().parents[1]
    required = [
        "README.md",
        "PRIVACY.md",
        "SECURITY.md",
        "LIMITATIONS.md",
        "DATA_RETENTION.md",
        "INSTALL_WINDOWS.md",
        "ANDROID_PWA.md",
        "USER_GUIDE.md",
        "CHANGELOG.md",
        ".gitignore",
        ".env.example",
    ]
    for relative in required:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_root / relative, target)

    shutil.copytree(source_root / "web_pwa", tmp_path / "web_pwa")
    report = run_release_diagnostics(
        tmp_path,
        strict=True,
        persist=False,
    )

    assert report.passed is True
    assert report.error_count == 0
