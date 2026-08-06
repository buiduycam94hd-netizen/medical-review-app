"""Tests for the v1.0 stable API and PWA metadata."""

from fastapi.testclient import TestClient

from api.main import app
from core.app_version import APP_VERSION


client = TestClient(app)


def test_health_and_pwa_shell():
    health = client.get("/api/health")
    root = client.get("/")

    assert health.status_code == 200
    assert health.json()["version"] == APP_VERSION
    assert health.json()["human_review_studio"] is True
    assert health.json()["privacy_safe_logging"] is True
    assert health.json()["hardened_uploads"] is True
    assert health.json()["hierarchical_chapter_synthesis"] is True
    assert health.json()["transparent_chunk_coverage"] is True
    assert health.json()["vietnamese_language_integrity_gate"] is True
    assert health.json()["strict_language_export"] is True
    assert health.json()["language_policy_version"] == "vi-1"
    assert root.status_code == 200
    assert "Medical Review App" in root.text


def test_manifest_has_required_installability_fields():
    response = client.get("/manifest.webmanifest")

    assert response.status_code == 200
    manifest = response.json()
    sizes = {icon["sizes"] for icon in manifest["icons"]}

    assert manifest["start_url"] == "/"
    assert manifest["display"] == "standalone"
    assert {"192x192", "512x512"} <= sizes
