"""Tests for document hashing."""

from __future__ import annotations

import hashlib

import pytest

from services.document_hasher import sha256_file


def test_sha256_file(tmp_path):
    path = tmp_path / "source.bin"
    content = b"Medical Review App"
    path.write_bytes(content)

    assert sha256_file(path) == hashlib.sha256(content).hexdigest()


def test_sha256_file_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        sha256_file(tmp_path / "missing.pdf")
