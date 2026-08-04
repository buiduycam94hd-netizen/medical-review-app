"""Release-candidate metadata tests for hierarchical synthesis v1.1."""

from pathlib import Path

from core.app_version import APP_VERSION, PROCESSING_VERSION, RELEASE_CHANNEL
from services.cache_service import PROMPT_VERSION


def test_v110_rc_metadata():
    assert APP_VERSION == "1.1.0-rc.2"
    assert RELEASE_CHANNEL == "release-candidate"
    assert PROCESSING_VERSION == "v1.1-rc2"
    assert PROMPT_VERSION == "v1.1-rc2"


def test_v110_pwa_cache_name():
    service_worker = Path("web_pwa/service-worker.js").read_text(
        encoding="utf-8"
    )
    assert (
        'const CACHE_NAME = "medical-review-shell-v1.1.0-rc.2";'
        in service_worker
    )


def test_env_example_has_hierarchical_safety_controls():
    text = Path(".env.example").read_text(encoding="utf-8")
    assert text.count("GEMINI_API_KEY=") == 1
    assert "MAX_TOTAL_CHUNKS=240" in text
    assert "GEMINI_MAX_OUTPUT_TOKENS=8192" in text
    assert "GEMINI_MAX_RETRIES=5" in text
    assert "GEMINI_REQUEST_INTERVAL_SECONDS=4.2" in text


def test_old_v10_chunk_limit_does_not_truncate_v11(monkeypatch):
    from core.ai_settings import AISettings

    monkeypatch.delenv("MAX_TOTAL_CHUNKS", raising=False)
    monkeypatch.setenv("MAX_SYNTHESIS_CHUNKS", "12")
    assert AISettings.from_environment().max_chunks == 240
