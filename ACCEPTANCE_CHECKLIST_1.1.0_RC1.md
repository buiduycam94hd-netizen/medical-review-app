# Checklist nghiệm thu Medical Review App v1.1.0-rc.1

## A. Nhánh và môi trường

- [ ] Nhánh `feature/v1.1-hierarchical-chapter-synthesis` được tạo từ `main` sạch.
- [ ] Virtual environment hoạt động.
- [ ] Không có dữ liệu runtime hoặc secret được stage.

## B. Kiểm tra tự động

- [ ] `python -m pytest -q` đạt.
- [ ] `python release_check_cli.py --strict` đạt.
- [ ] Python, PowerShell và JavaScript không có lỗi cú pháp.

## C. Nghiệm thu Mock

- [ ] Project một nguồn hoàn tất.
- [ ] Project nhiều nguồn hoàn tất.
- [ ] Có `chapter_plan`, `coverage_report`, `review_bundle` và DOCX.
- [ ] `chunks_processed == chunks_total`.
- [ ] `omitted_chunks == 0`.
- [ ] Chương được ghép đúng thứ tự.

## D. Nghiệm thu Gemini live

- [ ] Guideline dài được đọc cả đầu, giữa và cuối.
- [ ] Không có chương quan trọng bị mất không cảnh báo.
- [ ] Độ dài phù hợp mức `chuyên sâu` khi nguồn đủ.
- [ ] Khi gặp 429/503, app retry và tiếp tục hoặc báo lỗi rõ ràng.
- [ ] Chạy lại project tái sử dụng cache.
- [ ] `generation_metrics.json` có số lượt gọi; không có prompt hoặc response.

## E. DOCX và nội dung

- [ ] DOCX mở bằng Microsoft Word.
- [ ] DOCX mở bằng LibreOffice.
- [ ] Mục lục hiển thị các chương.
- [ ] Không có placeholder hoặc token nội bộ.
- [ ] Claim nguy cơ cao được bác sĩ đối chiếu nguồn.
- [ ] Không coi nội dung mock là nội dung y khoa thật.

## F. Dữ liệu và bảo mật

- [ ] API key chỉ ở RAM và không xuất hiện trong Git, SQLite hoặc log.
- [ ] Không dùng tài liệu có thông tin định danh người bệnh.
- [ ] PWA không cache API, JSON y khoa hoặc DOCX.
- [ ] `workspace`, `data`, `logs`, `.runtime`, `.env`, `backups` không được commit.
- [ ] SQLite vẫn là schema 3.

## G. Phát hành

- [ ] PR RC được GitHub Actions thông qua.
- [ ] Tag `v1.1.0-rc.1` chỉ tạo sau merge.
- [ ] Stable chỉ promote sau khi toàn bộ mục bắt buộc được nghiệm thu.
