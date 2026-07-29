"""Tests for defensive JSON extraction."""

from __future__ import annotations

from pydantic import BaseModel

from services.json_repair_service import validate_json_as_model


class SampleModel(BaseModel):
    name: str
    value: int


def test_validate_json_from_code_fence():
    response = """```json
    {"name": "test", "value": 3}
    ```"""

    parsed = validate_json_as_model(response, SampleModel)

    assert parsed.name == "test"
    assert parsed.value == 3
