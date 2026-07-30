"""Tests for framework-neutral UI state helpers."""

from ui.session_state import (
    ensure_pipeline_state,
    reset_pipeline_state,
    uploaded_file_fingerprint,
)


def test_ensure_and_reset_pipeline_state():
    state = {}
    ensure_pipeline_state(state)

    assert "source_report" in state
    assert state["review_spec"] is None

    state["uploaded_name"] = "source.pdf"
    state["uploaded_bytes"] = b"%PDF-test"
    state["upload_fingerprint"] = "abc"
    state["review_spec"] = object()

    reset_pipeline_state(state, keep_upload=True)

    assert state["uploaded_name"] == "source.pdf"
    assert state["review_spec"] is None


def test_uploaded_file_fingerprint_changes_with_content():
    first = uploaded_file_fingerprint("source.pdf", b"first")
    second = uploaded_file_fingerprint("source.pdf", b"second")

    assert first != second
