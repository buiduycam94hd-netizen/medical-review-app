"""Gemini structured-output client and deterministic mock client."""

from __future__ import annotations

import copy
import re
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

from schemas.review_schema import (
    BulletBlock,
    InfoBoxBlock,
    ParagraphBlock,
    TableBlock,
)
from schemas.synthesis_result_schema import (
    ChunkSummary,
    EvidencePoint,
    EvidenceRecord,
    GeneratedReview,
    GeneratedSection,
)
from services.json_repair_service import validate_json_as_model


ModelT = TypeVar("ModelT", bound=BaseModel)


_UNSUPPORTED_JSON_SCHEMA_KEYS = {
    "$schema",
    "default",
    "discriminator",
    "examples",
    "exclusiveMaximum",
    "exclusiveMinimum",
    "maxLength",
    "maxProperties",
    "minLength",
    "minProperties",
    "multipleOf",
    "pattern",
    "uniqueItems",
    "unevaluatedProperties",
}


def _normalize_gemini_json_schema(value: Any) -> Any:
    """Convert Pydantic JSON Schema to Gemini's supported JSON Schema subset."""
    if isinstance(value, list):
        return [_normalize_gemini_json_schema(item) for item in value]

    if not isinstance(value, dict):
        return value

    normalized: dict[str, Any] = {}

    for key, item in value.items():
        if key in _UNSUPPORTED_JSON_SCHEMA_KEYS:
            continue

        if key == "const":
            normalized["enum"] = [item]
            continue

        if key in {"properties", "$defs"} and isinstance(item, dict):
            normalized[key] = {
                name: _normalize_gemini_json_schema(schema)
                for name, schema in item.items()
            }
            continue

        normalized[key] = _normalize_gemini_json_schema(item)

    return normalized


def _response_json_schema(model_type: type[BaseModel]) -> dict[str, Any]:
    """Build a detached, Gemini-compatible JSON Schema."""
    schema = copy.deepcopy(model_type.model_json_schema())
    normalized = _normalize_gemini_json_schema(schema)

    if not isinstance(normalized, dict):
        raise TypeError("The generated response JSON Schema is not an object.")

    return normalized


class StructuredAIClient(Protocol):
    """Minimal interface required by the synthesis service."""

    def generate_structured(
        self,
        prompt: str,
        model_type: type[ModelT],
        *,
        temperature: float = 0.1,
    ) -> ModelT:
        ...

    def close(self) -> None:
        ...


class GeminiStructuredClient:
    """Google Gen AI SDK client using standard JSON Schema output."""

    def __init__(self, api_key: str, model: str) -> None:
        if not api_key:
            raise ValueError("api_key must not be empty.")

        try:
            from google import genai
        except ImportError as exc:
            raise RuntimeError(
                "google-genai is not installed. Run: "
                "python -m pip install google-genai"
            ) from exc

        self._model = model
        self._client = genai.Client(api_key=api_key)

    def generate_structured(
        self,
        prompt: str,
        model_type: type[ModelT],
        *,
        temperature: float = 0.1,
    ) -> ModelT:
        from google.genai import types

        schema = _response_json_schema(model_type)

        response = self._client.models.generate_content(
            model=self._model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_json_schema=schema,
            ),
        )

        if response.parsed is not None:
            if isinstance(response.parsed, model_type):
                return response.parsed

            return model_type.model_validate(response.parsed)

        if not response.text:
            raise RuntimeError("Gemini returned an empty structured response.")

        return validate_json_as_model(response.text, model_type)

    def close(self) -> None:
        self._client.close()


class MockStructuredClient:
    """Offline deterministic client for tests and development."""

    def generate_structured(
        self,
        prompt: str,
        model_type: type[ModelT],
        *,
        temperature: float = 0.1,
    ) -> ModelT:
        del temperature

        if model_type is ChunkSummary:
            chunk_id = self._extract(prompt, "CHUNK_ID") or "chunk_0001"
            source_file = self._extract(prompt, "SOURCE_FILE") or "source.pdf"
            page_numbers = self._extract_pages(prompt)

            payload = ChunkSummary(
                chunk_id=chunk_id,
                source_file=source_file,
                page_numbers=page_numbers,
                summary=(
                    "Bản tóm tắt mô phỏng được tạo từ nội dung nguồn "
                    "để kiểm tra toàn bộ pipeline mà không gọi API."
                ),
                key_points=[
                    "Nội dung được giữ liên kết với số trang nguồn.",
                    "Không thực thi mã do mô hình tạo ra.",
                ],
                recommendations=[],
                medication_details=[],
                evidence_points=[
                    EvidencePoint(
                        statement=(
                            "Pipeline có thể tạo dữ liệu có cấu trúc "
                            "từ tài liệu nguồn."
                        ),
                        page_numbers=page_numbers,
                        category="other",
                    )
                ],
                limitations=[
                    "Đây là kết quả mock, không phải tổng hợp y khoa thật."
                ],
            )
            return model_type.model_validate(payload.model_dump())

        if model_type is GeneratedReview:
            topic = self._extract(prompt, "TOPIC") or "Review y khoa mô phỏng"
            payload = GeneratedReview(
                title=topic,
                subtitle="Kết quả kiểm thử ngoại tuyến của Structured Synthesis",
                sections=[
                    GeneratedSection(
                        title="1. Phạm vi tài liệu",
                        level=2,
                        blocks=[
                            ParagraphBlock(
                                type="paragraph",
                                text=(
                                    "Tài liệu này được tạo ở chế độ mock nhằm "
                                    "kiểm tra luồng JSON đến DOCX."
                                ),
                            ),
                            InfoBoxBlock(
                                type="info_box",
                                title="Lưu ý",
                                text=(
                                    "Không sử dụng nội dung mock để ra quyết "
                                    "định lâm sàng."
                                ),
                            ),
                        ],
                    ),
                    GeneratedSection(
                        title="2. Kết quả kiểm thử",
                        level=2,
                        blocks=[
                            BulletBlock(
                                type="bullet",
                                bold_text="Structured output: ",
                                text="Đã được Pydantic kiểm tra.",
                            ),
                            TableBlock(
                                type="table",
                                headers=["Thành phần", "Trạng thái"],
                                rows=[
                                    ["Chunking", "Hoạt động"],
                                    ["Structured JSON", "Hoạt động"],
                                    ["ReviewSpec conversion", "Hoạt động"],
                                ],
                                caption="Bảng kiểm tra pipeline v0.3",
                            ),
                        ],
                    ),
                ],
                references=["Tài liệu nguồn được cung cấp trong phiên kiểm thử."],
                evidence_map=[
                    EvidenceRecord(
                        claim="Pipeline v0.3 hoạt động ở chế độ mock.",
                        source_file="source.pdf",
                        page_numbers=[1],
                    )
                ],
                warnings=[
                    "MOCK MODE: nội dung không phải kết quả Gemini thật."
                ],
            )
            return model_type.model_validate(payload.model_dump())

        raise TypeError(
            f"MockStructuredClient does not support {model_type.__name__}."
        )

    @staticmethod
    def _extract(prompt: str, label: str) -> str | None:
        match = re.search(
            rf"^{re.escape(label)}:\s*(.+)$",
            prompt,
            flags=re.MULTILINE,
        )
        return match.group(1).strip() if match else None

    @staticmethod
    def _extract_pages(prompt: str) -> list[int]:
        raw = MockStructuredClient._extract(prompt, "PAGE_NUMBERS") or "1"
        numbers = [
            int(value)
            for value in re.findall(r"\d+", raw)
        ]
        return sorted(set(numbers)) or [1]

    def close(self) -> None:
        return None
