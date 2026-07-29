"""Load and format version-controlled prompt templates."""

from __future__ import annotations

from pathlib import Path


class PromptTemplateError(ValueError):
    """Raised when a prompt template cannot be rendered safely."""


class _StrictMapping(dict[str, object]):
    def __missing__(self, key: str) -> object:
        raise PromptTemplateError(f"Missing prompt variable: {key}")


def load_prompt(prompt_dir: str | Path, prompt_name: str) -> str:
    """Read one UTF-8 prompt from the prompt directory."""
    path = Path(prompt_dir) / prompt_name

    if not path.exists():
        raise FileNotFoundError(f"Prompt not found: {path}")

    content = path.read_text(encoding="utf-8").strip()

    if not content:
        raise PromptTemplateError(f"Prompt is empty: {path}")

    return content


def render_prompt(template: str, **values: object) -> str:
    """Render a prompt and fail on missing variables."""
    try:
        return template.format_map(_StrictMapping(values))
    except ValueError as exc:
        raise PromptTemplateError(
            f"Prompt formatting failed: {exc}"
        ) from exc
