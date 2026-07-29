# Medical Review App

Ứng dụng hỗ trợ đọc, tổng hợp tài liệu y khoa và tạo bài review định dạng DOCX.

## Mục tiêu

- Nhận tài liệu PDF, DOCX và hình ảnh.
- Trích xuất văn bản, bảng và sơ đồ quan trọng.
- Tổng hợp nội dung y khoa thành dữ liệu có cấu trúc.
- Tạo tài liệu Word chuyên nghiệp bằng `python-docx`.
- Giữ nguyên sơ đồ gốc và diễn giải thuật toán theo từng bước.
- Ưu tiên chạy cục bộ và bảo vệ dữ liệu người dùng.

## Lộ trình

- v0.1: DOCX Engine
- v0.2: PDF Intake
- v0.3: Gemini Structured Synthesis
- v0.4: Figure Workflow
- v0.5: Clinical Quality Gate
- v0.6: Local Streamlit App
- v0.7: PWA Beta
- v1.0: Stable Release

## Cài đặt

Mở PowerShell tại thư mục dự án và chạy:

    py -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt

## Chạy ứng dụng

    python app.py

## Quyền riêng tư

Không commit các dữ liệu sau lên GitHub:

- API key.
- File `.env`.
- Tài liệu người bệnh.
- PDF nguồn.
- File Word đầu ra.
- File tạm do ứng dụng tạo ra.

## Repository

Repository GitHub:

`buiduycam94hd-netizen/medical-review-app`

## PDF Intake v0.2

Kiểm tra một PDF:

```powershell
python pdf_intake_cli.py "E:\duong-dan\tai-lieu.pdf"
```

Kiểm tra và tạo thumbnail:

```powershell
python pdf_intake_cli.py "E:\duong-dan\tai-lieu.pdf" --thumbnails
```

Kết quả JSON và thumbnail được lưu trong `workspace/`, không được commit lên
GitHub. Phiên bản này chưa thực hiện OCR; PDF scan được nhận diện để xử lý ở
giai đoạn sau.
