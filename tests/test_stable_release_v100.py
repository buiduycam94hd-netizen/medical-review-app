# Historical v1.0 compatibility and Windows startup tests.

from pathlib import Path


def test_v100_remains_in_release_history():
    changelog = Path("CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.0.0" in changelog
    assert "first stable release" in changelog


def test_windows_start_script_uses_compatible_rng():
    script = Path("scripts/start_app.ps1").read_text(encoding="utf-8")

    assert "RandomNumberGenerator]::Fill" not in script
    assert "RandomNumberGenerator]::Create()" in script
    assert "$Rng.GetBytes($Bytes)" in script
    assert "$Rng.Dispose()" in script
