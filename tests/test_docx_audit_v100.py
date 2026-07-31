from docx import Document

from services.docx_audit import audit_docx


def test_docx_audit_returns_content_free_counts(tmp_path):
    path = tmp_path / "review.docx"
    document = Document()
    document.add_heading("Review", level=1)
    document.add_paragraph("Public medical literature summary")
    document.add_table(rows=1, cols=2)
    document.save(path)

    result = audit_docx(path)

    assert result.passed is True
    assert result.zip_integrity_ok is True
    assert result.heading_count == 1
    assert result.table_count == 1
    assert result.section_count == 1
    assert len(result.sha256) == 64
