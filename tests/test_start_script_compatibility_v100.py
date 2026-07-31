"""Compatibility test for the Windows PowerShell startup script."""

from pathlib import Path


def test_start_app_uses_compatible_random_generator_api():
    script = Path("scripts/start_app.ps1").read_text(
        encoding="utf-8"
    )

    assert "RandomNumberGenerator]::Fill" not in script
    assert "RandomNumberGenerator]::Create()" in script
    assert "$Rng.GetBytes($Bytes)" in script
    assert "$Rng.Dispose()" in script
