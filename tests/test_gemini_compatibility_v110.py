"""Gemini request compatibility regression tests for v1.1 RC2."""

from __future__ import annotations

import json

import sys
from types import ModuleType, SimpleNamespace

from core.ai_settings import AISettings
from schemas.chapter_synthesis_schema import (
    AICallMetric,
    ChapterDraft,
    ChapterPlan,
    GenerationMetrics,
)
from services.gemini_client import (
    GeminiStructuredClient,
    _operation_output_tokens,
    _response_json_schema,
)


def _walk(value):
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)


def test_blank_model_environment_uses_safe_default(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "   ")
    monkeypatch.setenv("GEMINI_MAX_OUTPUT_TOKENS", "   ")
    settings = AISettings.from_environment()
    assert settings.model == "gemini-2.5-flash"
    assert settings.max_output_tokens == 8192


def test_schema_is_conservative_for_provider_compatibility():
    schema = _response_json_schema(ChapterDraft)
    nodes = list(_walk(schema))
    assert all("additionalProperties" not in node for node in nodes)
    assert all("oneOf" not in node for node in nodes)
    assert all(node.get("type") != "null" for node in nodes)


def test_operation_output_tokens_are_bounded():
    assert _operation_output_tokens(ChapterPlan, 32768) == 4096
    assert _operation_output_tokens(ChapterDraft, 32768) == 8192
    assert _operation_output_tokens(ChapterDraft, 4096) == 4096


def test_invalid_schema_request_falls_back_to_local_validation(monkeypatch):
    calls: list[dict[str, object]] = []

    class FakeGenerateContentConfig:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            calls.append(
                {
                    "model": model,
                    "contents": contents,
                    "config": config.kwargs,
                }
            )
            if "response_json_schema" in config.kwargs:
                raise RuntimeError(
                    "400 INVALID_ARGUMENT: Request contains an invalid argument"
                )
            return SimpleNamespace(
                parsed={
                    "review_title": "Shock",
                    "chapters": [
                        {
                            "chapter_id": "chapter_01",
                            "title": "Đại cương",
                            "purpose": "Mô tả phạm vi",
                            "target_word_count": 500,
                            "required_topics": [],
                        },
                        {
                            "chapter_id": "chapter_02",
                            "title": "Chẩn đoán",
                            "purpose": "Mô tả chẩn đoán",
                            "target_word_count": 500,
                            "required_topics": [],
                        },
                        {
                            "chapter_id": "chapter_03",
                            "title": "Điều trị",
                            "purpose": "Mô tả điều trị",
                            "target_word_count": 500,
                            "required_topics": [],
                        },
                    ],
                    "warnings": [],
                },
                text=None,
                usage_metadata=None,
                candidates=[SimpleNamespace(finish_reason="STOP")],
            )

    class FakeClient:
        def __init__(self, *, api_key):
            assert api_key == "test-key"
            self.models = FakeModels()

        def close(self):
            return None

    google_module = ModuleType("google")
    genai_module = ModuleType("google.genai")
    types_module = ModuleType("google.genai.types")
    genai_module.Client = FakeClient
    genai_module.types = types_module
    types_module.GenerateContentConfig = FakeGenerateContentConfig
    google_module.genai = genai_module

    monkeypatch.setitem(sys.modules, "google", google_module)
    monkeypatch.setitem(sys.modules, "google.genai", genai_module)
    monkeypatch.setitem(sys.modules, "google.genai.types", types_module)

    client = GeminiStructuredClient(
        api_key="test-key",
        model="gemini-2.5-flash",
        max_output_tokens=32768,
        request_interval_seconds=0,
    )
    result = client.generate_structured("Create a plan", ChapterPlan)

    assert result.review_title == "Shock"
    assert len(calls) == 2
    assert calls[0]["config"]["max_output_tokens"] == 4096
    assert "response_json_schema" in calls[0]["config"]
    assert "response_json_schema" not in calls[1]["config"]
    assert "YÊU CẦU TƯƠNG THÍCH JSON" in calls[1]["contents"]
    metrics = client.get_call_metrics()
    assert metrics[0].attempts == 2
    assert "schema_fallback" in (metrics[0].finish_reason or "")


def test_generation_metrics_totals_survive_json_round_trip():
    original = GenerationMetrics(
        model="gemini-2.5-flash",
        mode="live",
        calls=[
            AICallMetric(
                operation="ChapterPlan",
                model_type="ChapterPlan",
                prompt_characters=1200,
                attempts=1,
                duration_ms=250.0,
                input_tokens=300,
                output_tokens=120,
                total_tokens=420,
                finish_reason="STOP",
                status="completed",
            )
        ],
    )

    payload = original.model_dump_json()
    raw = json.loads(payload)
    restored = GenerationMetrics.model_validate_json(payload)

    assert "total_calls" not in raw
    assert restored.total_calls == 1
    assert restored.total_input_tokens == 300
    assert restored.total_output_tokens == 120
