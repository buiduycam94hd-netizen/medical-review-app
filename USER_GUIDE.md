# User Guide

1. Create a local project and choose a retention policy.
2. Add up to five public PDF, DOCX, PNG, or JPEG sources.
3. Confirm source metadata and select one primary source.
4. Run the pipeline in mock mode or Gemini live BYOK mode.
5. Open Human Review Studio.
6. Review each section, claim-source map, numeric value, dose, and unit.
7. Crop and approve figures manually.
8. Mark high-risk claims and sections only after source verification.
9. Run strict DOCX preflight.
10. Export and open the verified DOCX before distribution.

A successful automated check is not a substitute for medical expert approval.

## Pipeline tổng hợp theo chương v1.1

Sau khi bắt đầu job, app lần lượt lập danh mục chunk, tạo dàn ý, trích bằng
chứng và viết từng chương. Màn hình tiến trình hiển thị độ phủ chunk, số
EvidenceUnit, số chương và số lượt gọi AI.

Sau khi hoàn tất, nên tải và kiểm tra ít nhất:

- `coverage_report.json`: xác nhận `omitted_chunks` bằng 0.
- `chapter_plan.json`: kiểm tra dàn ý có phù hợp chủ đề.
- `review_bundle.json`: lưu nội dung, evidence và provenance trung gian.
- `generation_metrics.json`: chỉ chứa metadata gọi AI, không chứa prompt.
- `medical_review.docx`: bản Word để bác sĩ nghiệm thu.

Khi app báo vượt `MAX_TOTAL_CHUNKS`, không nên tăng giới hạn một cách máy móc.
Hãy cân nhắc RPM, chi phí và độ liên quan của bộ nguồn trước khi chỉnh `.env`.
