"""Local orchestration service used by the Streamlit MVP."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core.ai_settings import AISettings
from renderer.docx_renderer import render_review
from schemas.quality_gate_schema import QualityGateReport
from schemas.review_schema import ReviewSpec
from schemas.source_document_schema import PDFInspectionReport
from schemas.synthesis_request_schema import SynthesisRequest
from schemas.synthesis_result_schema import ChunkSummary
from services.clinical_quality_gate import run_quality_gate
from services.gemini_client import (
    GeminiStructuredClient,
    MockStructuredClient,
)
from services.pdf_parser import inspect_pdf
from services.synthesis_service import SynthesisService
from services.workspace_manager import create_workspace, safe_name


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROMPT_DIR = PROJECT_ROOT / "prompts"


@dataclass(frozen=True, slots=True)
class LocalRunPaths:
    """Files created by one local UI run."""

    root: Path
    source_pdf: Path
    thumbnails_dir: Path
    intake_json: Path
    review_json: Path
    quality_json: Path
    output_docx: Path


@dataclass(frozen=True, slots=True)
class SynthesisStageResult:
    """Structured synthesis result for UI presentation."""

    review_spec: ReviewSpec
    summaries: list[ChunkSummary]
    warnings: list[str]


def create_local_run(
    workspace_root: str | Path,
    original_name: str,
    source_bytes: bytes,
) -> LocalRunPaths:
    """Create a private workspace and save one uploaded PDF."""
    if not original_name.lower().endswith(".pdf"):
        raise ValueError("Only PDF files are accepted.")

    if not source_bytes:
        raise ValueError("The uploaded PDF is empty.")

    if not source_bytes.lstrip().startswith(b"%PDF-"):
        raise ValueError("The uploaded file does not have a valid PDF header.")

    root = create_workspace(
        base_dir=workspace_root,
        source_name=original_name,
        suffix="streamlit",
    )
    source_name = f"{safe_name(Path(original_name).stem)}.pdf"
    source_pdf = root / source_name
    source_pdf.write_bytes(source_bytes)

    return LocalRunPaths(
        root=root,
        source_pdf=source_pdf,
        thumbnails_dir=root / "page_thumbnails",
        intake_json=root / "inspection_report.json",
        review_json=root / "review_spec.json",
        quality_json=root / "quality_gate_report.json",
        output_docx=root / "medical_review.docx",
    )


def run_pdf_stage(
    paths: LocalRunPaths,
    *,
    max_thumbnail_pages: int = 12,
) -> PDFInspectionReport:
    """Run PDF Intake and persist its structured report."""
    report = inspect_pdf(
        paths.source_pdf,
        render_thumbnails=True,
        thumbnail_dir=paths.thumbnails_dir,
        max_thumbnail_pages=max_thumbnail_pages,
        thumbnail_zoom=0.35,
    )
    report.to_json_file(paths.intake_json)
    return report


def run_synthesis_stage(
    paths: LocalRunPaths,
    source_report: PDFInspectionReport,
    request: SynthesisRequest,
    settings: AISettings,
    *,
    use_mock: bool,
) -> SynthesisStageResult:
    """Run mock or live Gemini synthesis and persist ReviewSpec."""
    client = (
        MockStructuredClient()
        if use_mock
        else GeminiStructuredClient(
            api_key=settings.require_api_key(),
            model=settings.model,
        )
    )

    try:
        service = SynthesisService(
            client=client,
            prompt_dir=PROMPT_DIR,
            temperature=settings.temperature,
        )
        summaries, truncated = service.summarize_chunks(
            source_report,
            request,
        )
        generated = service.synthesize_review(
            report=source_report,
            request=request,
            summaries=summaries,
            chunks_truncated=truncated,
        )
        review_spec = generated.to_review_spec()
        paths.review_json.write_text(
            review_spec.model_dump_json(indent=2),
            encoding="utf-8",
        )

        return SynthesisStageResult(
            review_spec=review_spec,
            summaries=summaries,
            warnings=list(generated.warnings),
        )
    finally:
        client.close()


def run_quality_stage(
    paths: LocalRunPaths,
    review_spec: ReviewSpec,
    source_report: PDFInspectionReport,
    *,
    fail_on_warning: bool = False,
) -> QualityGateReport:
    """Run the deterministic quality gate and save its report."""
    report = run_quality_gate(
        review_spec,
        source_report,
        asset_base_dir=paths.root,
        fail_on_warning=fail_on_warning,
    )
    paths.quality_json.write_text(
        report.model_dump_json(indent=2),
        encoding="utf-8",
    )
    return report


def run_docx_stage(
    paths: LocalRunPaths,
    review_spec: ReviewSpec,
) -> tuple[Path, list[str]]:
    """Render the validated ReviewSpec into a DOCX file."""
    created_path, warnings = render_review(
        spec=review_spec,
        output_path=paths.output_docx,
        asset_base_dir=paths.root,
    )
    return Path(created_path), list(warnings)
