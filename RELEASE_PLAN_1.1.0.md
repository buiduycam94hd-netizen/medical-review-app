# Medical Review App v1.1.0 — Hierarchical Chapter Synthesis

## Mục tiêu

v1.1.0 giải quyết tình trạng bài review ngắn và bỏ sót phần cuối tài liệu bằng
pipeline phân tầng:

```text
intake toàn bộ nguồn
→ lập danh mục toàn bộ chunk
→ lập dàn ý chung
→ trích EvidenceUnit từ từng chunk
→ viết từng chương độc lập
→ ghép chương bằng code cố định
→ Quality Gate
→ DOCX
```

## Phạm vi RC1

- Không còn lấy mặc định 12 chunk đầu.
- Xử lý tuần tự toàn bộ chunk trong ngưỡng an toàn cấu hình.
- Không cắt âm thầm khi vượt ngưỡng.
- Tạo `ChapterPlan`, `EvidenceUnit`, `ChapterDraft`, `CoverageReport` và
  `ReviewBundle`.
- Cache dàn ý, từng chunk evidence và từng chapter draft.
- Retry lỗi quota hoặc lỗi dịch vụ Gemini bằng exponential backoff.
- Pacing request tuần tự, cấu hình được bằng `.env`.
- Ghi số token và finish reason khi SDK cung cấp, không ghi prompt hoặc model
  response.
- Giữ nguyên SQLite schema 3, ReviewSpec, renderer và project v1.0.

## Ngoài phạm vi

- OCR cho PDF scan.
- Citation Vancouver hoàn chỉnh theo từng claim.
- Cloud nhiều người dùng.
- Xử lý song song nhiều request Gemini.
- Tự động kết luận tính đúng đắn lâm sàng.

## Artifact mới

```text
source_structure.json
chunk_catalog.json
chapter_plan.json
evidence_store.json
coverage_report.json
review_bundle.json
generation_metrics.json
chapters/chapter_*.json
```

## Điều kiện phát hành Stable

- Toàn bộ test và release diagnostics đạt.
- Nghiệm thu Mock đạt.
- Nghiệm thu Gemini live với ít nhất một guideline dài và một project nhiều
  nguồn đạt.
- `coverage_report.omitted_chunks == 0`.
- Không có API key, prompt hoặc nội dung nguồn trong log.
- DOCX mở được bằng Word và LibreOffice.
- Project v1.0 cũ vẫn mở, chỉnh sửa và xuất Word được.

## RC3 hotfix gate

Before promotion to `v1.1.0` stable, RC3 must pass the Vietnamese Language
Integrity acceptance checklist. DOCX export is not accepted when
`language_integrity_report.json` is missing or has a status other than `PASSED`.
The regression corpus includes the mixed-diacritic RC2 output and the untranslated
English sentence found during real-world acceptance.
