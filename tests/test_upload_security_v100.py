import io
import zipfile

import fitz
import pytest
from PIL import Image

from services.upload_security import sanitize_upload_name, validate_upload


def pdf_bytes(password: str | None = None) -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Public medical guideline")
    if password:
        content = document.tobytes(
            encryption=fitz.PDF_ENCRYPT_AES_256,
            owner_pw=password,
            user_pw=password,
        )
    else:
        content = document.tobytes()
    document.close()
    return content


def test_filename_is_reduced_to_safe_basename():
    assert sanitize_upload_name(r"..\folder\guideline.pdf") == "guideline.pdf"


def test_valid_pdf_is_accepted():
    result = validate_upload("guideline.pdf", pdf_bytes())
    assert result.extension == ".pdf"
    assert len(result.sha256) == 64


def test_password_protected_pdf_is_rejected():
    with pytest.raises(ValueError, match="Password-protected"):
        validate_upload("protected.pdf", pdf_bytes("secret"))


def test_docx_path_traversal_is_rejected():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "x")
        archive.writestr("word/document.xml", "x")
        archive.writestr("../escape.txt", "x")

    with pytest.raises(ValueError, match="unsafe path"):
        validate_upload("source.docx", buffer.getvalue())


def test_image_extension_must_match_content():
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16)).save(buffer, format="PNG")

    with pytest.raises(ValueError, match="does not match"):
        validate_upload("figure.jpg", buffer.getvalue())
