# Medical Review App v1.1.0-rc.2

RC2 sửa lỗi tương thích Gemini được phát hiện khi nghiệm thu live RC1.

## Sửa lỗi chính

- Tránh `400 INVALID_ARGUMENT` do model rỗng, output-token quá cao hoặc JSON Schema không tương thích.
- Mặc định `GEMINI_MODEL=gemini-2.5-flash` khi biến môi trường trống.
- Mặc định `GEMINI_MAX_OUTPUT_TOKENS=8192`; lập dàn ý dùng tối đa 4096 token.
- Loại các constraint schema dễ bị endpoint cũ từ chối, nhưng vẫn kiểm tra nghiêm ngặt bằng Pydantic sau khi nhận kết quả.
- Khi Gemini từ chối schema, thử đúng một lần ở JSON mode rồi kiểm tra cục bộ.
- Thông báo lỗi mới nêu operation, model và token limit, không ghi API key, prompt hoặc tài liệu nguồn.

## Tương thích

- SQLite schema vẫn là version 3.
- Không thay đổi ReviewSpec hoặc DOCX renderer.
- Project và cache RC1 vẫn được giữ; prompt/processing version đổi sang `v1.1-rc2` để tránh tái sử dụng kết quả AI không tương thích.

- Bổ sung regression test xác nhận tổng số Gemini call và token được tính đúng sau khi đọc lại JSON metrics.
- Added a regression test for Gemini metrics JSON round-trip.
