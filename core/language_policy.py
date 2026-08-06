"""Versioned output-language policy for Medical Review App v1.1 RC3."""

from __future__ import annotations


LANGUAGE_POLICY_VERSION = "vi-1"
MAX_LANGUAGE_REPAIR_ATTEMPTS = 2


def is_vietnamese_language(language: str | None) -> bool:
    """Return whether a user language value requests Vietnamese output."""
    normalized = " ".join((language or "").strip().lower().split())
    return normalized in {
        "vi",
        "vi-vn",
        "vietnamese",
        "tiếng việt",
        "tieng viet",
    }


def language_policy_prompt(language: str | None) -> str:
    """Return the provider prompt block for the requested output language."""
    if not is_vietnamese_language(language):
        return ""

    return """
LANGUAGE POLICY — VIETNAMESE (BẮT BUỘC)
- Mọi nội dung dành cho người đọc phải viết bằng tiếng Việt Unicode đầy đủ dấu.
- Không được viết tiếng Việt không dấu, kể cả tiêu đề, heading, bảng hoặc chú thích.
- Giữ nguyên tên thuốc, tên nghiên cứu, tên thiết bị, từ viết tắt, số liệu, đơn vị,
  citation, EvidenceUnit ID và thuật ngữ tiếng Anh cần thiết.
- Không chuyển tên riêng hoặc từ viết tắt sang dạng có dấu.
- Chuẩn hóa văn bản theo Unicode NFC.
- Nếu không chắc cách viết một thuật ngữ tiếng Việt, giữ thuật ngữ tiếng Anh trong
  ngoặc thay vì viết tiếng Việt không dấu.
""".strip()


def append_language_policy(prompt: str, language: str | None) -> str:
    """Append the central language policy exactly once."""
    policy = language_policy_prompt(language)
    if not policy or "LANGUAGE POLICY — VIETNAMESE" in prompt:
        return prompt
    return f"{prompt.rstrip()}\n\n{policy}\n"
