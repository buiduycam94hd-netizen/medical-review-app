# Medical Review App 1.1.0-rc.1

Đây là release candidate đầu tiên của pipeline tổng hợp theo chương.

## Thay đổi chính

- Lập danh mục và xử lý toàn bộ chunk trong ngưỡng an toàn.
- Không còn âm thầm chỉ dùng các chunk đầu tài liệu.
- Lập dàn ý toàn bài trước khi viết.
- Trích bằng chứng có source, chunk và trang.
- Viết, cache và lưu từng chương độc lập.
- Ghép chương bằng code cố định thay vì yêu cầu AI viết lại toàn bài.
- Có báo cáo độ phủ và thống kê gọi AI an toàn.
- Retry và pacing cho Gemini API.
- Giữ nguyên SQLite schema 3 và tương thích project v1.0.

## Lưu ý

- Đây chưa phải bản stable.
- Chất lượng y khoa phải được bác sĩ nghiệm thu với tài liệu thật.
- OCR và citation Vancouver theo claim chưa thuộc phạm vi RC1.
- Số từ mục tiêu là định hướng; app không được bịa thêm nội dung khi nguồn thiếu.
