"""Local Streamlit MVP for Medical Review App v0.6."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from core.ai_settings import AISettings
from schemas.synthesis_request_schema import SynthesisRequest
from services.local_pipeline import (
    LocalRunPaths,
    create_local_run,
    run_docx_stage,
    run_pdf_stage,
    run_quality_stage,
    run_synthesis_stage,
)
from ui.session_state import (
    ensure_pipeline_state,
    reset_pipeline_state,
    uploaded_file_fingerprint,
)


PROJECT_ROOT = Path(__file__).resolve().parent
WORKSPACE_ROOT = PROJECT_ROOT / "workspace"


def _read_bytes(path: str | Path) -> bytes:
    return Path(path).read_bytes()


def _render_page_gallery(paths: LocalRunPaths, limit: int = 8) -> None:
    images = sorted(paths.thumbnails_dir.glob("page_*.png"))[:limit]

    if not images:
        st.info("Chưa có preview trang.")
        return

    columns = st.columns(4)

    for index, image_path in enumerate(images):
        with columns[index % 4]:
            st.image(
                str(image_path),
                caption=image_path.stem.replace("_", " "),
                use_container_width=True,
            )


def _render_review_preview(review_spec) -> None:
    st.subheader(review_spec.title)

    if review_spec.subtitle:
        st.caption(review_spec.subtitle)

    for section in review_spec.sections:
        with st.expander(section.title, expanded=False):
            for block in section.blocks:
                payload = block.model_dump()
                block_type = payload.get("type")

                if block_type == "paragraph":
                    st.write(payload.get("text", ""))
                elif block_type == "bullet":
                    text = " ".join(
                        item
                        for item in (
                            payload.get("bold_text"),
                            payload.get("text"),
                        )
                        if item
                    )
                    st.markdown(f"- {text}")
                elif block_type == "numbered_step":
                    st.markdown(
                        f"**{payload.get('title', '')}** "
                        f"{payload.get('text', '')}"
                    )
                elif block_type == "info_box":
                    st.info(
                        " ".join(
                            item
                            for item in (
                                payload.get("title"),
                                payload.get("text"),
                            )
                            if item
                        )
                    )
                elif block_type == "table":
                    headers = payload.get("headers") or []
                    rows = payload.get("rows") or []
                    st.dataframe(
                        [dict(zip(headers, row)) for row in rows],
                        use_container_width=True,
                    )
                elif block_type == "figure":
                    figure_path = Path(payload.get("path", ""))

                    if not figure_path.is_absolute():
                        run_paths = st.session_state.get("run_paths")
                        if run_paths is not None:
                            figure_path = run_paths.root / figure_path

                    if figure_path.exists():
                        st.image(
                            str(figure_path),
                            caption=payload.get("caption"),
                            use_container_width=True,
                        )


def _render_quality_report(report) -> None:
    metrics = report.metrics
    columns = st.columns(4)
    columns[0].metric("Claims", metrics.total_claims)
    columns[1].metric(
        "Truy vết nguồn",
        f"{metrics.source_coverage_ratio:.0%}",
    )
    columns[2].metric(
        "Hỗ trợ số liệu",
        f"{metrics.numeric_support_ratio:.0%}",
    )
    columns[3].metric(
        "Lỗi / Cảnh báo",
        f"{metrics.error_count} / {metrics.warning_count}",
    )

    if report.passed:
        st.success("Quality Gate đạt theo cấu hình hiện tại.")
    else:
        st.error("Quality Gate chưa đạt. Cần xử lý các mục bên dưới.")

    if report.issues:
        st.dataframe(
            [
                {
                    "Mức": issue.severity,
                    "Mã": issue.code,
                    "Nhóm": issue.category,
                    "Mục": issue.section_title or "",
                    "Thông báo": issue.message,
                    "Khắc phục": issue.remediation or "",
                }
                for issue in report.issues
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.write("Không phát hiện vấn đề có cấu trúc.")


st.set_page_config(
    page_title="Medical Review App",
    page_icon="🩺",
    layout="wide",
)

ensure_pipeline_state(st.session_state)
settings = AISettings.from_environment()

st.title("Medical Review App")
st.caption(
    "v0.6 Local Streamlit MVP — PDF Intake → Structured Synthesis "
    "→ Clinical Quality Gate → DOCX"
)

with st.sidebar:
    st.header("Cấu hình")

    mode_label = st.radio(
        "Chế độ AI",
        options=("Mock — không gọi API", "Gemini live"),
        index=0 if settings.mock_ai else 1,
    )
    use_mock = mode_label.startswith("Mock")

    topic = st.text_input("Chủ đề review", value="Sốc tim")
    audience = st.text_input(
        "Đối tượng đọc",
        value="Bác sĩ và nhân viên y tế",
    )
    detail_level = st.selectbox(
        "Mức độ chi tiết",
        options=("tóm tắt", "tiêu chuẩn", "chuyên sâu"),
        index=2,
    )
    fail_on_warning = st.checkbox(
        "Quality Gate nghiêm ngặt",
        value=False,
    )

    st.divider()
    st.write(f"**Model:** `{settings.model}`")
    st.write(f"**Chunk tối đa:** `{settings.max_chunks}`")

    no_phi_confirmed = st.checkbox(
        "Tôi xác nhận PDF không chứa thông tin định danh người bệnh",
        value=False,
        help=(
            "Bắt buộc khi gọi Gemini live. Không tải dữ liệu nhận dạng "
            "người bệnh lên dịch vụ bên ngoài."
        ),
    )

    if st.button("Đặt lại phiên xử lý", use_container_width=True):
        reset_pipeline_state(st.session_state, keep_upload=False)
        st.rerun()

st.warning(
    "Ứng dụng hỗ trợ soạn thảo và kiểm tra tài liệu; không thay thế đánh giá "
    "lâm sàng, thẩm định chuyên gia hoặc quyết định điều trị."
)

uploaded = st.file_uploader(
    "Chọn một PDF nguồn",
    type=["pdf"],
    accept_multiple_files=False,
)

if uploaded is not None:
    uploaded_bytes = uploaded.getvalue()
    fingerprint = uploaded_file_fingerprint(
        uploaded.name,
        uploaded_bytes,
    )

    if fingerprint != st.session_state.upload_fingerprint:
        reset_pipeline_state(st.session_state, keep_upload=False)
        st.session_state.upload_fingerprint = fingerprint
        st.session_state.uploaded_name = uploaded.name
        st.session_state.uploaded_bytes = uploaded_bytes

    st.success(
        f"Đã nhận `{uploaded.name}` "
        f"({len(uploaded_bytes) / 1024 / 1024:.2f} MB)."
    )

stage_tabs = st.tabs(
    (
        "1. PDF Intake",
        "2. Tổng hợp AI",
        "3. Quality Gate",
        "4. Xuất DOCX",
    )
)

with stage_tabs[0]:
    st.subheader("Phân tích PDF")

    analyze_disabled = st.session_state.uploaded_bytes is None

    if st.button(
        "Chạy PDF Intake",
        disabled=analyze_disabled,
        type="primary",
    ):
        try:
            with st.spinner("Đang đọc PDF và tạo preview..."):
                paths = create_local_run(
                    WORKSPACE_ROOT,
                    st.session_state.uploaded_name,
                    st.session_state.uploaded_bytes,
                )
                report = run_pdf_stage(paths)
                st.session_state.run_paths = paths
                st.session_state.source_report = report
                st.session_state.review_spec = None
                st.session_state.quality_report = None
                st.session_state.docx_path = None
                st.session_state.last_error = None
        except Exception as exc:
            st.session_state.last_error = str(exc)
            st.error(f"PDF Intake thất bại: {exc}")

    source_report = st.session_state.source_report
    run_paths = st.session_state.run_paths

    if source_report is not None and run_paths is not None:
        columns = st.columns(4)
        columns[0].metric("Số trang", source_report.metadata.page_count)
        columns[1].metric("Loại PDF", source_report.document_kind)
        columns[2].metric(
            "Trang có text",
            source_report.text_page_count + source_report.mixed_page_count,
        )
        columns[3].metric(
            "Ký tự trích xuất",
            source_report.total_text_character_count,
        )

        _render_page_gallery(run_paths)

        st.download_button(
            "Tải inspection_report.json",
            data=_read_bytes(run_paths.intake_json),
            file_name="inspection_report.json",
            mime="application/json",
        )

with stage_tabs[1]:
    st.subheader("Structured AI Synthesis")

    if st.session_state.source_report is None:
        st.info("Hãy hoàn tất PDF Intake trước.")
    else:
        if not use_mock and not no_phi_confirmed:
            st.warning(
                "Cần xác nhận PDF không chứa thông tin định danh trước khi "
                "gọi Gemini live."
            )

        synthesis_disabled = (
            not topic.strip()
            or (
                not use_mock
                and not no_phi_confirmed
            )
        )

        if st.button(
            "Tạo ReviewSpec",
            disabled=synthesis_disabled,
            type="primary",
        ):
            try:
                request = SynthesisRequest(
                    topic=topic.strip(),
                    audience=audience.strip(),
                    language="vi",
                    detail_level=detail_level,
                    max_chunk_chars=settings.max_chunk_chars,
                    max_chunks=settings.max_chunks,
                )

                with st.spinner("Đang tổng hợp nội dung có cấu trúc..."):
                    result = run_synthesis_stage(
                        st.session_state.run_paths,
                        st.session_state.source_report,
                        request,
                        settings,
                        use_mock=use_mock,
                    )
                    st.session_state.review_spec = result.review_spec
                    st.session_state.synthesis_warnings = result.warnings
                    st.session_state.quality_report = None
                    st.session_state.docx_path = None
                    st.session_state.last_error = None
            except Exception as exc:
                st.session_state.last_error = str(exc)
                st.error(f"Structured Synthesis thất bại: {exc}")

    review_spec = st.session_state.review_spec

    if review_spec is not None:
        for warning in st.session_state.synthesis_warnings:
            st.warning(warning)

        _render_review_preview(review_spec)

        st.download_button(
            "Tải review_spec.json",
            data=_read_bytes(st.session_state.run_paths.review_json),
            file_name="review_spec.json",
            mime="application/json",
        )

with stage_tabs[2]:
    st.subheader("Clinical Quality Gate")

    if st.session_state.review_spec is None:
        st.info("Hãy tạo ReviewSpec trước.")
    else:
        if st.button("Chạy Quality Gate", type="primary"):
            try:
                with st.spinner("Đang đối chiếu nội dung và nguồn..."):
                    quality_report = run_quality_stage(
                        st.session_state.run_paths,
                        st.session_state.review_spec,
                        st.session_state.source_report,
                        fail_on_warning=fail_on_warning,
                    )
                    st.session_state.quality_report = quality_report
                    st.session_state.last_error = None
            except Exception as exc:
                st.session_state.last_error = str(exc)
                st.error(f"Quality Gate thất bại: {exc}")

    quality_report = st.session_state.quality_report

    if quality_report is not None:
        _render_quality_report(quality_report)

        st.download_button(
            "Tải quality_gate_report.json",
            data=_read_bytes(st.session_state.run_paths.quality_json),
            file_name="quality_gate_report.json",
            mime="application/json",
        )

with stage_tabs[3]:
    st.subheader("Tạo tài liệu Word")

    if st.session_state.review_spec is None:
        st.info("Hãy tạo ReviewSpec trước.")
    else:
        quality_report = st.session_state.quality_report

        if quality_report is None:
            st.warning("Nên chạy Quality Gate trước khi xuất DOCX.")
        elif not quality_report.passed:
            st.error(
                "Quality Gate chưa đạt. Chỉ xuất bản nháp để sửa, "
                "không dùng lâm sàng."
            )

        if st.button("Tạo DOCX", type="primary"):
            try:
                with st.spinner("Đang tạo file Word..."):
                    created_path, warnings = run_docx_stage(
                        st.session_state.run_paths,
                        st.session_state.review_spec,
                    )
                    st.session_state.docx_path = created_path
                    st.session_state.render_warnings = warnings
                    st.session_state.last_error = None
            except Exception as exc:
                st.session_state.last_error = str(exc)
                st.error(f"Tạo DOCX thất bại: {exc}")

    if st.session_state.docx_path is not None:
        for warning in st.session_state.render_warnings:
            st.warning(warning)

        st.success("DOCX đã được tạo trong workspace riêng của phiên.")

        st.download_button(
            "Tải Medical Review DOCX",
            data=_read_bytes(st.session_state.docx_path),
            file_name="medical_review.docx",
            mime=(
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            ),
            type="primary",
        )

st.divider()
st.caption(
    "Mọi PDF, JSON, preview và DOCX được lưu trong thư mục local `workspace/` "
    "đã bị Git bỏ qua."
)
