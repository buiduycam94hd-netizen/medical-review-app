"""Tests for the v1.0 release-candidate API and PWA metadata."""

from fastapi.testclient import TestClient

from api.main import app


client = TestClient(app)


def test_health_and_pwa_shell():
    health = client.get("/api/health")
    root = client.get("/")

    assert health.status_code == 200
    assert health.json()["version"] == "1.0.0-rc.1"
    assert health.json()["human_review_studio"] is True
    assert health.json()["privacy_safe_logging"] is True
    assert health.json()["hardened_uploads"] is True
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
