"""Strict upload validation for supported local project sources."""

from __future__ import annotations

import hashlib
import io
import warnings
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import fitz
from PIL import Image


SUPPORTED_UPLOAD_EXTENSIONS = {".pdf", ".docx", ".png", ".jpg", ".jpeg"}
MAX_ARCHIVE_ENTRIES = 5000
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
MAX_IMAGE_PIXELS = 80_000_000
_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
}


@dataclass(frozen=True, slots=True)
class ValidatedUpload:
    safe_name: str
    extension: str
    media_type: str
    sha256: str
    size_bytes: int


def sanitize_upload_name(original_name: str) -> str:
    if not original_name or "\x00" in original_name:
        raise ValueError("The upload filename is invalid.")

    normalized = original_name.replace("\\", "/")
    basename = PurePosixPath(normalized).name.strip().rstrip(". ")

    if not basename or basename in {".", ".."}:
        raise ValueError("The upload filename is invalid.")

    stem = Path(basename).stem.upper()
    if stem in _WINDOWS_RESERVED:
        raise ValueError("The upload filename is reserved by Windows.")

    return basename


def _media_type(extension: str) -> str:
    return {
        ".pdf": "application/pdf",
        ".docx": (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        ),
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
    }[extension]


def _validate_pdf(content: bytes) -> None:
    if not content.lstrip().startswith(b"%PDF-"):
        raise ValueError("The file does not have a valid PDF header.")

    try:
        document = fitz.open(stream=content, filetype="pdf")
    except Exception as exc:
        raise ValueError("The PDF is invalid or damaged.") from exc

    try:
        if document.needs_pass:
            raise ValueError("Password-protected PDFs are not supported.")
        if document.page_count < 1:
            raise ValueError("The PDF contains no pages.")
    finally:
        document.close()


def _validate_docx(content: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_ARCHIVE_ENTRIES:
                raise ValueError("The DOCX archive contains too many entries.")

            total_uncompressed = 0
            names: set[str] = set()
            for info in infos:
                member = PurePosixPath(info.filename)
                if member.is_absolute() or ".." in member.parts:
                    raise ValueError("The DOCX archive contains an unsafe path.")
                total_uncompressed += int(info.file_size)
                if total_uncompressed > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                    raise ValueError("The DOCX expands beyond the safety limit.")
                names.add(info.filename)

            required = {"[Content_Types].xml", "word/document.xml"}
            if not required <= names:
                raise ValueError("The DOCX package is incomplete.")

            corrupt = archive.testzip()
            if corrupt is not None:
                raise ValueError("The DOCX archive contains a corrupt entry.")
    except zipfile.BadZipFile as exc:
        raise ValueError("The DOCX file is not a valid ZIP package.") from exc


def _validate_image(extension: str, content: bytes) -> None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(content)) as image:
                actual = (image.format or "").upper()
                width, height = image.size
                image.verify()
    except Image.DecompressionBombWarning as exc:
        raise ValueError("The image exceeds the decompression safety limit.") from exc
    except Exception as exc:
        raise ValueError("The image file is invalid or damaged.") from exc

    if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
        raise ValueError("The image dimensions exceed the safety limit.")

    allowed = {"PNG"} if extension == ".png" else {"JPEG"}
    if actual not in allowed:
        raise ValueError(
            f"Image content type {actual or 'unknown'} does not match {extension}."
        )


def validate_upload(
    original_name: str,
    content: bytes,
) -> ValidatedUpload:
    if not content:
        raise ValueError("The uploaded source is empty.")

    safe_name = sanitize_upload_name(original_name)
    extension = Path(safe_name).suffix.lower()

    if extension not in SUPPORTED_UPLOAD_EXTENSIONS:
        raise ValueError("Supported source types: PDF, DOCX, PNG, JPG, JPEG.")

    if extension == ".pdf":
        _validate_pdf(content)
    elif extension == ".docx":
        _validate_docx(content)
    else:
        _validate_image(extension, content)

    return ValidatedUpload(
        safe_name=safe_name,
        extension=extension,
        media_type=_media_type(extension),
        sha256=hashlib.sha256(content).hexdigest(),
        size_bytes=len(content),
    )
