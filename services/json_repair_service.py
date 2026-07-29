"""Defensive parsing for structured model responses."""

from __future__ import annotations

import json
from typing import TypeVar

from pydantic import BaseModel


ModelT = TypeVar("ModelT", bound=BaseModel)


def extract_json_object(text: str) -> str:
    """Extract the first complete top-level JSON object from text."""
    cleaned = text.strip()

    if cleaned.startswith("```"):
        lines = cleaned.splitlines()

        if lines:
            lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        cleaned = "\n".join(lines).strip()

    start = cleaned.find("{")

    if start < 0:
        raise ValueError("No JSON object found in model response.")

    depth = 0
    in_string = False
    escaped = False

    for index in range(start, len(cleaned)):
        character = cleaned[index]

        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue

        if character == '"':
            in_string = True
        elif character == "{":
            depth += 1
        elif character == "}":
            depth -= 1

            if depth == 0:
                return cleaned[start:index + 1]

    raise ValueError("JSON object is incomplete.")


def validate_json_as_model(
    text: str,
    model_type: type[ModelT],
) -> ModelT:
    """Parse a model response and validate it with Pydantic."""
    payload = json.loads(extract_json_object(text))
    return model_type.model_validate(payload)
