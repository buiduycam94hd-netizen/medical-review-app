import json

from services.safe_logging import configure_safe_logging, safe_log_event


def test_safe_logging_writes_only_allowed_fields(tmp_path):
    configure_safe_logging(tmp_path)
    safe_log_event(
        "request_completed",
        request_id="abc",
        method="GET",
        path="/api/health",
        status_code=200,
        document_text="must-not-appear",
        api_key="must-not-appear",
    )

    line = (tmp_path / "app.jsonl").read_text(encoding="utf-8").strip()
    payload = json.loads(line)

    assert payload["event"] == "request_completed"
    assert payload["request_id"] == "abc"
    assert "document_text" not in payload
    assert "api_key" not in payload
    assert "must-not-appear" not in line
