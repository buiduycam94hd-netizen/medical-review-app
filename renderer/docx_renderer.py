"""Render a validated ReviewSpec into a professional DOCX document."""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from renderer.word_styles import (
    DARK_BLUE,
    LIGHT_BLUE_HEX,
    TABLE_HEADER_HEX,
    add_page_number,
    add_toc_field,
    enable_field_updates,
    prevent_row_split,
    repeat_table_header,
    set_cell_background,
    set_run_font,
    setup_page,
    setup_styles,
)
from schemas.language_integrity_schema import LanguageIntegrityReport
from schemas.review_schema import (
    BulletBlock,
    FigureBlock,
    InfoBoxBlock,
    NumberedStepBlock,
    ParagraphBlock,
    ReviewSpec,
    TableBlock,
)


SYSTEM_CITATION_PATTERNS = (
    r"\[cite:\s*[^\]]+\]",
    r"cite.*?",
    r":contentReference\[[^\]]+\]\{[^}]*\}",
    r"【[^】]*(?:turn|source|filecite)[^】]*】",
)


def clean_text(value: object) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\u00a0", " ")
    for pattern in SYSTEM_CITATION_PATTERNS:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" +([,.;:!?])", r"\1", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    return text.strip()


def set_picture_alt_text(inline_shape, alt_text: str) -> None:
    doc_pr = inline_shape._inline.docPr
    doc_pr.set("descr", clean_text(alt_text))
    doc_pr.set("title", clean_text(alt_text)[:120])


class DocxRenderer:
    def __init__(self, spec: ReviewSpec, asset_base_dir: Path) -> None:
        self.spec = spec
        self.asset_base_dir = Path(asset_base_dir)
        self.document = Document()
        self.warnings: list[str] = []

        setup_page(self.document)
        setup_styles(self.document)
        enable_field_updates(self.document)
        self._setup_header_footer()

    def _setup_header_footer(self) -> None:
        for section in self.document.sections:
            header = section.header.paragraphs[0]
            header.alignment = WD_ALIGN_PARAGRAPH.CENTER
            header_run = header.add_run(clean_text(self.spec.short_title))
            set_run_font(header_run, size_pt=9)
            header_run.font.color.rgb = DARK_BLUE

            footer = section.footer.paragraphs[0]
            add_page_number(footer)

    def _add_title_page(self) -> None:
        paragraph = self.document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_before = Pt(90)
        title_run = paragraph.add_run(clean_text(self.spec.title))
        set_run_font(title_run, size_pt=20, bold=True)
        title_run.font.color.rgb = DARK_BLUE

        if self.spec.subtitle:
            subtitle = self.document.add_paragraph()
            subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
            subtitle_run = subtitle.add_run(clean_text(self.spec.subtitle))
            set_run_font(subtitle_run, size_pt=13)
            subtitle_run.italic = True

        if self.spec.author:
            author = self.document.add_paragraph()
            author.alignment = WD_ALIGN_PARAGRAPH.CENTER
            author.paragraph_format.space_before = Pt(30)
            author_run = author.add_run(clean_text(self.spec.author))
            set_run_font(author_run, size_pt=11)

        if self.spec.document_date:
            date_paragraph = self.document.add_paragraph()
            date_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            date_run = date_paragraph.add_run(clean_text(self.spec.document_date))
            set_run_font(date_run, size_pt=11)

        self.document.add_page_break()

    def _add_toc(self) -> None:
        heading = self.document.add_heading("MỤC LỤC", level=1)
        heading.alignment = WD_ALIGN_PARAGRAPH.LEFT
        toc_paragraph = self.document.add_paragraph()
        add_toc_field(toc_paragraph)
        self.document.add_page_break()

    def _add_paragraph(self, block: ParagraphBlock) -> None:
        paragraph = self.document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
        paragraph.paragraph_format.space_after = Pt(8)
        run = paragraph.add_run(clean_text(block.text))
        set_run_font(run, size_pt=12)
        run.bold = block.bold
        run.italic = block.italic

    def _add_bullet(self, block: BulletBlock) -> None:
        paragraph = self.document.add_paragraph(style="List Bullet")
        paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
        paragraph.paragraph_format.space_after = Pt(6)
        if block.bold_text:
            bold_run = paragraph.add_run(clean_text(block.bold_text))
            set_run_font(bold_run, size_pt=12, bold=True)
        text_run = paragraph.add_run(clean_text(block.text))
        set_run_font(text_run, size_pt=12)

    def _add_numbered_step(self, block: NumberedStepBlock) -> None:
        paragraph = self.document.add_paragraph(style="List Number")
        paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
        label_run = paragraph.add_run(f"{clean_text(block.label)}: ")
        set_run_font(label_run, size_pt=12, bold=True)
        text_run = paragraph.add_run(clean_text(block.text))
        set_run_font(text_run, size_pt=12)

    def _add_info_box(self, block: InfoBoxBlock) -> None:
        table = self.document.add_table(rows=1, cols=1)
        table.style = "Table Grid"
        cell = table.cell(0, 0)
        set_cell_background(cell, LIGHT_BLUE_HEX)
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
        if block.title:
            title_run = paragraph.add_run(f"{clean_text(block.title)}\n")
            set_run_font(title_run, size_pt=12, bold=True)
            title_run.font.color.rgb = DARK_BLUE
        body_run = paragraph.add_run(clean_text(block.text))
        set_run_font(body_run, size_pt=12)
        body_run.italic = True
        body_run.font.color.rgb = DARK_BLUE
        self.document.add_paragraph()

    def _add_table(self, block: TableBlock) -> None:
        if block.caption:
            caption = self.document.add_paragraph(style="Medical Caption")
            caption.add_run(clean_text(block.caption))

        table = self.document.add_table(rows=1, cols=len(block.headers))
        table.style = "Table Grid"
        header_row = table.rows[0]
        repeat_table_header(header_row)
        prevent_row_split(header_row)

        for index, header_text in enumerate(block.headers):
            cell = header_row.cells[index]
            cell.text = clean_text(header_text)
            set_cell_background(cell, TABLE_HEADER_HEX)
            paragraph = cell.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            for run in paragraph.runs:
                set_run_font(run, size_pt=11, bold=True)
                run.font.color.rgb = RGBColor(255, 255, 255)

        for row_values in block.rows:
            row = table.add_row()
            prevent_row_split(row)
            for index, cell_text in enumerate(row_values):
                cell = row.cells[index]
                cell.text = clean_text(cell_text)
                paragraph = cell.paragraphs[0]
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                paragraph.paragraph_format.line_spacing = 1.15
                for run in paragraph.runs:
                    set_run_font(run, size_pt=10.5)

        self.document.add_paragraph()

    def _add_figure(self, block: FigureBlock) -> None:
        image_path = Path(block.path)
        if not image_path.is_absolute():
            image_path = self.asset_base_dir / image_path

        if not image_path.exists():
            message = f"Không tìm thấy hình: {image_path}"
            if block.required:
                raise FileNotFoundError(message)
            self.warnings.append(message)
            self._add_info_box(
                InfoBoxBlock(
                    type="info_box",
                    title="Cảnh báo hình ảnh",
                    text=message,
                )
            )
            return

        paragraph = self.document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = paragraph.add_run()
        inline_shape = run.add_picture(str(image_path), width=Cm(block.width_cm))
        if block.alt_text:
            set_picture_alt_text(inline_shape, block.alt_text)

        caption = self.document.add_paragraph(style="Medical Caption")
        caption.add_run(clean_text(block.caption))

        if block.source_note:
            source = self.document.add_paragraph()
            source.alignment = WD_ALIGN_PARAGRAPH.CENTER
            source.paragraph_format.keep_with_next = True
            source_run = source.add_run(clean_text(block.source_note))
            set_run_font(source_run, size_pt=9)
            source_run.italic = True

    def _add_references(self) -> None:
        if not self.spec.references:
            return
        self.document.add_heading("TÀI LIỆU THAM KHẢO", level=1)
        for number, reference in enumerate(self.spec.references, start=1):
            paragraph = self.document.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            paragraph.paragraph_format.first_line_indent = Cm(-0.6)
            paragraph.paragraph_format.left_indent = Cm(0.6)
            run = paragraph.add_run(f"{number}. {clean_text(reference)}")
            set_run_font(run, size_pt=10.5)

    def build(self) -> Document:
        self._add_title_page()
        self._add_toc()

        for section in self.spec.sections:
            self.document.add_heading(clean_text(section.title), level=section.level)
            for block in section.blocks:
                if isinstance(block, ParagraphBlock):
                    self._add_paragraph(block)
                elif isinstance(block, BulletBlock):
                    self._add_bullet(block)
                elif isinstance(block, NumberedStepBlock):
                    self._add_numbered_step(block)
                elif isinstance(block, InfoBoxBlock):
                    self._add_info_box(block)
                elif isinstance(block, TableBlock):
                    self._add_table(block)
                elif isinstance(block, FigureBlock):
                    self._add_figure(block)
                else:
                    raise TypeError(f"Unsupported block type: {type(block)!r}")

        self._add_references()
        return self.document


def load_review_spec(json_path: Path) -> ReviewSpec:
    json_path = Path(json_path)
    return ReviewSpec.model_validate_json(json_path.read_text(encoding="utf-8-sig"))


class LanguageIntegrityExportError(RuntimeError):
    """Raised when strict DOCX export receives a failed language report."""


def render_review(
    spec: ReviewSpec,
    output_path: Path,
    asset_base_dir: Path | None = None,
    *,
    language_report: LanguageIntegrityReport | None = None,
    strict_language: bool = False,
) -> tuple[Path, list[str]]:
    if strict_language and (language_report is None or language_report.status != "PASSED"):
        failed = language_report.failed_fields if language_report else "unknown"
        raise LanguageIntegrityExportError(
            "LANGUAGE_INTEGRITY_FAILED: DOCX export was blocked "
            f"because {failed} generated fields did not pass."
        )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    asset_base_dir = Path(asset_base_dir or Path.cwd())

    renderer = DocxRenderer(spec=spec, asset_base_dir=asset_base_dir)
    document = renderer.build()
    document.save(output_path)

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError(f"DOCX was not created correctly: {output_path}")

    Document(output_path)
    return output_path.resolve(), renderer.warnings
