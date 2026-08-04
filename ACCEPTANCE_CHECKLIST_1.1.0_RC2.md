# Acceptance Checklist v1.1.0-rc.2

- [x] App báo `1.1.0-rc.2` và `release-candidate`.
- [x] Toàn bộ pytest đạt.
- [x] `release_check_cli.py --strict` đạt.
- [x] `.env` dùng `GEMINI_MODEL=gemini-2.5-flash`.
- [x] `.env` dùng `GEMINI_MAX_OUTPUT_TOKENS=8192`.
- [x] Gemini live hoàn thành bước ChapterPlan.
- [x] Gemini live xử lý EvidenceUnit và chapter draft.
- [x] `coverage_report.json` có `omitted_chunks = 0`.
- [x] DOCX audit đạt và mở được bằng Word/LibreOffice.
- [x] Log không chứa API key, prompt, response hoặc văn bản tài liệu.
