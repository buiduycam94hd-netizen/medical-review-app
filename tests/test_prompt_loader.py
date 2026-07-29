"""Tests for prompt loading and strict rendering."""

from __future__ import annotations

import pytest

from services.prompt_loader import (
    PromptTemplateError,
    load_prompt,
    render_prompt,
)


def test_load_prompt_and_render(tmp_path):
    prompt = tmp_path / "sample.txt"
    prompt.write_text("Hello {name}", encoding="utf-8")

    template = load_prompt(tmp_path, "sample.txt")

    assert render_prompt(template, name="Doctor") == "Hello Doctor"


def test_render_prompt_rejects_missing_variable():
    with pytest.raises(PromptTemplateError):
        render_prompt("Hello {name}")
