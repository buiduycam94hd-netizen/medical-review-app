from uuid import uuid4

from fastapi.testclient import TestClient

from api.app_context import DATABASE
from api.main import app


def test_project_api_create_list_and_delete():
    DATABASE.initialize()
    title = f"API project {uuid4().hex[:8]}"

    with TestClient(app) as client:
        created = client.post(
            "/api/projects",
            json={
                "title": title,
                "topic": "Shock",
                "audience": "Physicians",
                "language": "en",
                "detail_level": "standard",
                "retention_policy": "keep",
            },
        )
        assert created.status_code == 201
        project_id = created.json()["project_id"]

        detail = client.get(f"/api/projects/{project_id}")
        assert detail.status_code == 200
        assert detail.json()["project"]["title"] == title

        deleted = client.delete(f"/api/projects/{project_id}")
        assert deleted.status_code == 204
