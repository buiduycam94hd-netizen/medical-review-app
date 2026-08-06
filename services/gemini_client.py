"""Gemini structured-output client and deterministic mock client."""

from __future__ import annotations

import copy
import json
import random
import re
import time
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

from schemas.chapter_synthesis_schema import (
    AICallMetric,
    ChapterDraft,
    ChapterPlan,
    ChapterPlanItem,
    ChunkEvidence,
    EvidenceCandidate,
)
from schemas.language_integrity_schema import LanguageRepairResponse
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
    # Kept out of the provider schema for compatibility across Gemini API
    # versions. Pydantic still enforces extra="forbid" locally after parsing.
    "additionalProperties",
}

_RETRYABLE_MARKERS = (
    "429",
    "500",
    "502",
    "503",
    "504",
    "RESOURCE_EXHAUSTED",
    "UNAVAILABLE",
    "DEADLINE_EXCEEDED",
    "INTERNAL",
)


def _normalize_gemini_json_schema(value: Any) -> Any:
    """Convert Pydantic JSON Schema to a conservative Gemini subset.

    The API's accepted schema subset has evolved over time. This normalizer
    deliberately avoids constraints known to trigger provider-side 400 errors
    on older endpoints while retaining local Pydantic validation.
    """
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

        if key == "oneOf":
            # anyOf has broader compatibility in Gemini structured outputs.
            normalized["anyOf"] = _normalize_gemini_json_schema(item)
            continue

        if key == "anyOf" and isinstance(item, list):
            branches = _normalize_gemini_json_schema(item)
            non_null = [
                branch
                for branch in branches
                if not (
                    isinstance(branch, dict)
                    and branch.get("type") == "null"
                )
            ]
            # Optional Pydantic fields are not in the parent's required list,
            # so dropping the explicit null branch keeps omission semantics and
            # avoids nullable-schema incompatibilities on older endpoints.
            if len(non_null) == 1 and len(non_null) != len(branches):
                branch = non_null[0]
                if isinstance(branch, dict):
                    normalized.update(branch)
                continue
            normalized["anyOf"] = non_null or branches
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


def _is_retryable_exception(exc: Exception) -> bool:
    """Return whether a provider error is likely transient or quota-related."""
    values = [
        getattr(exc, "status_code", None),
        getattr(exc, "code", None),
        getattr(getattr(exc, "response", None), "status_code", None),
        str(exc),
    ]
    text = " ".join(str(value) for value in values if value is not None).upper()
    return any(marker in text for marker in _RETRYABLE_MARKERS)




def _is_invalid_argument_exception(exc: Exception) -> bool:
    """Return whether Gemini rejected the request as a client-side 400."""
    values = [
        getattr(exc, "status_code", None),
        getattr(exc, "code", None),
        getattr(getattr(exc, "response", None), "status_code", None),
        str(exc),
    ]
    text = " ".join(str(value) for value in values if value is not None).upper()
    return "INVALID_ARGUMENT" in text or "400" in text


def _operation_output_tokens(
    model_type: type[BaseModel],
    configured_limit: int,
) -> int:
    """Use a conservative per-operation output limit.

    A chapter draft can be long, while planning and evidence extraction should
    stay compact. 8192 also remains compatible with older Gemini text models.
    """
    operation_caps: dict[type[BaseModel], int] = {
        ChapterPlan: 4096,
        ChunkEvidence: 8192,
        ChapterDraft: 8192,
        LanguageRepairResponse: 8192,
    }
    return max(1024, min(configured_limit, operation_caps.get(model_type, 8192)))


def _usage_value(usage: object | None, name: str) -> int | None:
    value = getattr(usage, name, None)
    return int(value) if isinstance(value, (int, float)) else None


class StructuredAIClient(Protocol):
    """Minimal interface required by synthesis services."""

    def generate_structured(
        self,
        prompt: str,
        model_type: type[ModelT],
        *,
        temperature: float = 0.1,
    ) -> ModelT:
        ...

    def get_call_metrics(self) -> list[AICallMetric]:
        ...

    def close(self) -> None:
        ...


class GeminiStructuredClient:
    """Google Gen AI SDK client with pacing, retry, and safe usage metrics."""

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        max_output_tokens: int = 8192,
        max_retries: int = 5,
        retry_base_seconds: float = 2.0,
        request_interval_seconds: float = 4.2,
    ) -> None:
        if not api_key:
            raise ValueError("api_key must not be empty.")
        if max_output_tokens < 1024:
            raise ValueError("max_output_tokens must be at least 1024.")
        if max_retries < 0:
            raise ValueError("max_retries must be non-negative.")
        if retry_base_seconds < 0 or request_interval_seconds < 0:
            raise ValueError("Retry and pacing durations must be non-negative.")

        try:
            from google import genai
        except ImportError as exc:
            raise RuntimeError(
                "google-genai is not installed. Run: "
                "python -m pip install google-genai"
            ) from exc

        normalized_model = model.strip()
        if not normalized_model:
            raise ValueError(
                "Gemini model is empty. Set GEMINI_MODEL=gemini-2.5-flash."
            )

        self._model = normalized_model
        self._client = genai.Client(api_key=api_key)
        self._max_output_tokens = max_output_tokens
        self._max_retries = max_retries
        self._retry_base_seconds = retry_base_seconds
        self._request_interval_seconds = request_interval_seconds
        self._next_allowed_at = 0.0
        self._metrics: list[AICallMetric] = []

    def _pace(self) -> None:
        remaining = self._next_allowed_at - time.monotonic()
        if remaining > 0:
            time.sleep(remaining)
        self._next_allowed_at = time.monotonic() + self._request_interval_seconds

    def generate_structured(
        self,
        prompt: str,
        model_type: type[ModelT],
        *,
        temperature: float = 0.1,
    ) -> ModelT:
        from google.genai import types

        schema = _response_json_schema(model_type)
        max_output_tokens = _operation_output_tokens(
            model_type,
            self._max_output_tokens,
        )
        started = time.perf_counter()
        attempts = 0
        last_error: Exception | None = None
        schema_fallback_used = False

        def request(*, use_schema: bool):
            nonlocal attempts
            attempts += 1
            self._pace()
            request_prompt = prompt
            config_kwargs: dict[str, Any] = {
                "response_mime_type": "application/json",
                "temperature": temperature,
                "max_output_tokens": max_output_tokens,
            }
            if use_schema:
                config_kwargs["response_json_schema"] = schema
            else:
                request_prompt = (
                    prompt
                    + "\n\nYÊU CẦU TƯƠNG THÍCH JSON: Trả về đúng một JSON object "
                    "khớp schema sau, không dùng markdown và không thêm giải thích:\n"
                    + json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
                )
            return self._client.models.generate_content(
                model=self._model,
                contents=request_prompt,
                config=types.GenerateContentConfig(**config_kwargs),
            )

        for attempt in range(self._max_retries + 1):
            try:
                response = request(use_schema=True)
            except Exception as exc:
                last_error = exc

                # A provider-side 400 can be caused by schema compatibility.
                # Retry exactly once without provider schema, then validate the
                # returned JSON locally with Pydantic. This is not a quota retry.
                if _is_invalid_argument_exception(exc):
                    try:
                        response = request(use_schema=False)
                        schema_fallback_used = True
                    except Exception as fallback_exc:
                        last_error = fallback_exc
                        break
                elif attempt < self._max_retries and _is_retryable_exception(exc):
                    delay = self._retry_base_seconds * (2**attempt)
                    delay += random.uniform(0, max(0.25, delay * 0.2))
                    time.sleep(min(delay, 60.0))
                    continue
                else:
                    break

            try:
                parsed: ModelT
                if response.parsed is not None:
                    if isinstance(response.parsed, model_type):
                        parsed = response.parsed
                    else:
                        parsed = model_type.model_validate(response.parsed)
                else:
                    if not response.text:
                        raise RuntimeError(
                            "Gemini returned an empty structured response."
                        )
                    parsed = validate_json_as_model(response.text, model_type)

                usage = getattr(response, "usage_metadata", None)
                candidates = getattr(response, "candidates", None) or []
                finish_reason = None
                if candidates:
                    raw_reason = getattr(candidates[0], "finish_reason", None)
                    finish_reason = (
                        str(raw_reason) if raw_reason is not None else None
                    )
                if schema_fallback_used:
                    finish_reason = (
                        f"{finish_reason or 'UNKNOWN'};schema_fallback"
                    )
                self._metrics.append(
                    AICallMetric(
                        operation=model_type.__name__,
                        model_type=model_type.__name__,
                        prompt_characters=len(prompt),
                        attempts=attempts,
                        duration_ms=round(
                            (time.perf_counter() - started) * 1000,
                            2,
                        ),
                        input_tokens=_usage_value(usage, "prompt_token_count"),
                        output_tokens=_usage_value(
                            usage,
                            "candidates_token_count",
                        ),
                        total_tokens=_usage_value(usage, "total_token_count"),
                        finish_reason=finish_reason,
                        status="completed",
                    )
                )
                return parsed
            except Exception as exc:
                last_error = exc
                if attempt >= self._max_retries or not _is_retryable_exception(exc):
                    break
                delay = self._retry_base_seconds * (2**attempt)
                delay += random.uniform(0, max(0.25, delay * 0.2))
                time.sleep(min(delay, 60.0))

        assert last_error is not None
        self._metrics.append(
            AICallMetric(
                operation=model_type.__name__,
                model_type=model_type.__name__,
                prompt_characters=len(prompt),
                attempts=max(1, attempts),
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
                status="failed",
                error_type=type(last_error).__name__,
            )
        )

        if _is_invalid_argument_exception(last_error):
            raise RuntimeError(
                "Gemini từ chối request structured output "
                f"(operation={model_type.__name__}, model={self._model}, "
                f"max_output_tokens={max_output_tokens}). "
                "Hãy đặt GEMINI_MODEL=gemini-2.5-flash và "
                "GEMINI_MAX_OUTPUT_TOKENS=8192, sau đó khởi động lại app. "
                f"Provider error: {last_error}"
            ) from last_error
        raise last_error

    def get_call_metrics(self) -> list[AICallMetric]:
        return list(self._metrics)

    def close(self) -> None:
        self._client.close()


class MockStructuredClient:
    """Offline deterministic client for tests and development."""

    def __init__(self) -> None:
        self._metrics: list[AICallMetric] = []

    def generate_structured(
        self,
        prompt: str,
        model_type: type[ModelT],
        *,
        temperature: float = 0.1,
    ) -> ModelT:
        del temperature
        started = time.perf_counter()

        if model_type is ChapterPlan:
            topic = self._extract(prompt, "TOPIC") or "Review y khoa mô phỏng"
            target = int(self._extract(prompt, "TARGET_TOTAL_WORDS") or "3500")
            all_titles = [
                "Phạm vi và đại cương",
                "Dịch tễ và gánh nặng bệnh",
                "Cơ sở sinh lý bệnh",
                "Biểu hiện lâm sàng",
                "Chẩn đoán và chẩn đoán phân biệt",
                "Phân tầng nguy cơ",
                "Chiến lược điều trị ban đầu",
                "Điều trị đặc hiệu và thuốc",
                "Theo dõi, tiên lượng và an toàn",
                "Giới hạn bằng chứng và thực hành",
            ]
            requested_count = int(self._extract(prompt, "MIN_CHAPTERS") or "6")
            titles = all_titles[: max(3, min(len(all_titles), requested_count))]
            per_chapter = max(200, target // len(titles))
            payload: BaseModel = ChapterPlan(
                review_title=topic,
                chapters=[
                    ChapterPlanItem(
                        chapter_id=f"chapter_{index:02d}",
                        title=title,
                        purpose=f"Tổng hợp có cấu trúc về {title.lower()}.",
                        target_word_count=per_chapter,
                        required_topics=[],
                    )
                    for index, title in enumerate(titles, start=1)
                ],
                warnings=["MOCK MODE: dàn ý chỉ dùng để kiểm thử."],
            )
        elif model_type is ChunkEvidence:
            chunk_id = self._extract(prompt, "CHUNK_ID") or "chunk_0001"
            source_file = self._extract(prompt, "SOURCE_FILE") or "source.pdf"
            page_numbers = self._extract_pages(prompt)
            chapter_ids = re.findall(
                r'"chapter_id"\s*:\s*"([^"]+)"',
                prompt,
            )
            payload = ChunkEvidence(
                chunk_id=chunk_id,
                source_file=source_file,
                page_numbers=page_numbers,
                evidence=[
                    EvidenceCandidate(
                        claim=(
                            "Nội dung nguồn được trích xuất thành đơn vị bằng "
                            "chứng có khả năng truy về trang."
                        ),
                        context="Kết quả mock cho kiểm thử pipeline v1.1.",
                        category="other",
                        evidence_type="background_fact",
                        page_numbers=page_numbers,
                        target_chapter_ids=chapter_ids[:2] or ["chapter_01"],
                        quantitative_details=[],
                        limitations=[
                            "Không sử dụng bằng chứng mock để quyết định lâm sàng."
                        ],
                        high_risk=False,
                    )
                ],
                limitations=[],
            )
        elif model_type is ChapterDraft:
            chapter_id = self._extract(prompt, "CHAPTER_ID") or "chapter_01"
            title = self._extract(prompt, "CHAPTER_TITLE") or "Chương mô phỏng"
            evidence_ids = re.findall(
                r'"evidence_id"\s*:\s*"([^"]+)"',
                prompt,
            )
            payload = ChapterDraft(
                chapter_id=chapter_id,
                title=title,
                blocks=[
                    ParagraphBlock(
                        type="paragraph",
                        text=(
                            "Chương này được tạo độc lập ở chế độ mock từ kho "
                            "bằng chứng có cấu trúc. Nội dung minh họa xác nhận "
                            "rằng pipeline có thể lập dàn ý, xử lý toàn bộ chunk, "
                            "lưu checkpoint và ghép chương bằng code cố định."
                        ),
                    ),
                    BulletBlock(
                        type="bullet",
                        bold_text="Truy xuất nguồn: ",
                        text="Mỗi EvidenceUnit giữ source, trang và chunk gốc.",
                    ),
                    InfoBoxBlock(
                        type="info_box",
                        title="Lưu ý kiểm thử",
                        text="Nội dung mock không có giá trị sử dụng lâm sàng.",
                    ),
                ],
                subsections=[
                    GeneratedSection(
                        title="Điểm cần chuyên gia xác nhận",
                        level=2,
                        blocks=[
                            ParagraphBlock(
                                type="paragraph",
                                text=(
                                    "Chuyên gia cần đối chiếu các claim nguy cơ cao "
                                    "với trang nguồn trước khi xuất bản."
                                ),
                            )
                        ],
                    )
                ],
                evidence_ids=list(dict.fromkeys(evidence_ids)),
                warnings=["MOCK MODE: chương không phải tổng hợp y khoa thật."],
            )
        elif model_type is LanguageRepairResponse:
            original = prompt.split("ORIGINAL_TEXT:\n", 1)[-1].strip()
            replacements = {
                "Tong quan": "Tổng quan",
                "tong quan": "tổng quan",
                " va ": " và ",
                "dinh nghia": "định nghĩa",
                "Dinh nghia": "Định nghĩa",
                "dieu tri": "điều trị",
                "Dieu tri": "Điều trị",
                "nghien cuu": "nghiên cứu",
                "Nghien cuu": "Nghiên cứu",
                "ho tro": "hỗ trợ",
                "Ho tro": "Hỗ trợ",
                "tuan hoan": "tuần hoàn",
                "Tuan hoan": "Tuần hoàn",
                "lam sang": "lâm sàng",
                "Lam sang": "Lâm sàng",
                "chan doan": "chẩn đoán",
                "Chan doan": "Chẩn đoán",
                "khuyen nghi": "khuyến nghị",
                "Khuyen nghi": "Khuyến nghị",
                "ket luan": "kết luận",
                "Ket luan": "Kết luận",
                "benh nhan": "bệnh nhân",
                "Benh nhan": "Bệnh nhân",
                "nguyen nhan": "nguyên nhân",
                "Nguyen nhan": "Nguyên nhân",
                "thiet bi": "thiết bị",
                "Thiet bi": "Thiết bị",
                "huyet dong": "huyết động",
                "Huyet dong": "Huyết động",
                "soc tim": "sốc tim",
                "Soc tim": "Sốc tim",
                "bang chung": "bằng chứng",
                "Bang chung": "Bằng chứng",
                "thuc hanh": "thực hành",
                "Thuc hanh": "Thực hành",
                "phuong phap": "phương pháp",
                "Phuong phap": "Phương pháp",
                "quan ly": "quản lý",
                "Quan ly": "Quản lý",
            }
            repaired = original
            for source, target in replacements.items():
                repaired = repaired.replace(source, target)
            repaired = repaired.replace("thuốc vận vận mạch", "thuốc vận mạch")
            repaired = repaired.replace("mức độho trợ", "mức độ hỗ trợ")
            repaired = repaired.replace("việcai cai", "việc cai")
            repaired = repaired.replace("\ufffe", "-").replace("\uffff", "-")
            payload = LanguageRepairResponse(
                repaired_text=repaired,
                changed_language_only=True,
                preserved_numbers=True,
                preserved_citations=True,
                preserved_medical_entities=True,
            )
        elif model_type is ChunkSummary:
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
        elif model_type is GeneratedReview:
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
        else:
            raise TypeError(
                f"MockStructuredClient does not support {model_type.__name__}."
            )

        self._metrics.append(
            AICallMetric(
                operation=model_type.__name__,
                model_type=model_type.__name__,
                prompt_characters=len(prompt),
                attempts=1,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
                status="completed",
            )
        )
        return model_type.model_validate(payload.model_dump())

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
        numbers = [int(value) for value in re.findall(r"\d+", raw)]
        return sorted(set(numbers)) or [1]

    def get_call_metrics(self) -> list[AICallMetric]:
        return list(self._metrics)

    def close(self) -> None:
        return None
