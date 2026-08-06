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

## Structured AI Synthesis v0.3

Luồng xử lý:

```text
PDF inspection report
→ chia nội dung thành chunk có số trang
→ tóm tắt từng chunk bằng structured output
→ tổng hợp thành ReviewSpec JSON
→ DOCX Engine tạo file Word
```

Kiểm thử ngoại tuyến, không dùng API:

```powershell
python structured_synthesis_cli.py `
    --report "E:\duong-dan\inspection_report.json" `
    --topic "Chủ đề review" `
    --mock `
    --output-docx "E:\Medical Review App\outputs\mock_review.docx"
```

Chạy thật với Gemini:

1. Tạo `.env` trên máy cá nhân.
2. Điền `GEMINI_API_KEY`.
3. Chạy lại với `--live`.

Ứng dụng dùng structured output và Pydantic; không thực thi mã Python do mô
hình tạo ra. API key, PDF nguồn, workspace và DOCX đầu ra không được commit.

## Figure Workflow v0.4

Luồng xử lý hình:

```text
PDF nguồn
→ render preview từng trang
→ phát hiện ảnh raster đủ lớn
→ crop trực quan theo bbox trên trang
→ người dùng chọn / loại / sửa caption
→ FigureBlock JSON
→ DOCX Engine chèn hình có caption, nguồn và alt text
```

Quét PDF:

```powershell
python figure_workflow_cli.py scan `
    --pdf "E:\duong-dan\guideline.pdf"
```

Liệt kê candidate:

```powershell
python figure_workflow_cli.py list `
    --manifest "E:\Medical Review App\workspace\...\figure_manifest.json"
```

Crop thủ công bằng tọa độ tương đối 0–1:

```powershell
python figure_workflow_cli.py crop `
    --manifest "E:\Medical Review App\workspace\...\figure_manifest.json" `
    --page 3 `
    --bbox-rel "0.08,0.18,0.92,0.78" `
    --caption "Hình 2. Thuật toán xử trí"
```

Sau khi chọn hình, dùng `build-docx` để tạo file QA trước khi đưa vào review
chính thức. Phiên bản này không tự gửi hình cho Gemini và không OCR nội dung
trong hình.

## Clinical Quality Gate v0.5

Quality Gate kiểm tra có cấu trúc trước khi tài liệu được dùng hoặc chia sẻ:

```text
ReviewSpec JSON + PDF inspection report
→ kiểm tra cấu trúc
→ phát hiện dữ liệu nhận dạng có thể có
→ đối chiếu số liệu và đơn vị với nguồn
→ ước lượng truy vết theo trang
→ kiểm tra nguồn hình và tài liệu tham khảo
→ quality_gate_report.json
```

Chạy:

```powershell
python quality_gate_cli.py `
    --review "E:\duong-dan\review_spec.json" `
    --source-report "E:\duong-dan\inspection_report.json" `
    --output-json ".\workspace\quality_gate_report.json"
```

Quality Gate là lớp kiểm tra xác định và có thể lặp lại. Điểm tương đồng nguồn
không chứng minh một phát biểu đúng về lâm sàng; tài liệu vẫn phải được bác sĩ
có chuyên môn duyệt trước khi sử dụng.

## Local Streamlit MVP v0.6

Khởi động ứng dụng local:

```powershell
python -m streamlit run streamlit_app.py
```

Luồng giao diện:

```text
Upload PDF
→ PDF Intake và preview trang
→ Structured AI Synthesis ở mock hoặc Gemini live
→ Clinical Quality Gate
→ tạo và tải DOCX
```

Chế độ Gemini live yêu cầu `GEMINI_API_KEY` trong `.env` và xác nhận tài liệu
không chứa thông tin định danh người bệnh. Toàn bộ file tạm được lưu cục bộ
trong `workspace/`, không được commit lên GitHub.

## FastAPI + PWA Beta v0.7

Khởi động backend và PWA trên máy local:

```powershell
python run_pwa.py
```

Mở `http://127.0.0.1:8000`; API docs ở `http://127.0.0.1:8000/docs`.

PWA dùng FastAPI để nhận PDF và chạy pipeline nền, sau đó giao diện thăm dò
trạng thái job và tải các artifact. Service worker chỉ cache phần giao diện;
không cache API, PDF, JSON y khoa hoặc DOCX. Trạng thái job hiện được lưu trong
bộ nhớ của một tiến trình và mất khi server khởi động lại.

Bản beta mặc định chỉ bind vào `127.0.0.1`. Không triển khai trực tiếp ra
Internet và không gửi thông tin định danh người bệnh.

## Persistent Projects & Multi-source v0.8

v0.8 lưu project và job bằng SQLite local, hỗ trợ tối đa 5 nguồn PDF, DOCX,
PNG hoặc JPEG trong một project, tóm tắt từng nguồn độc lập rồi hợp nhất thành
ReviewSpec. Cache dùng SHA-256, model, prompt version và processing version để
tránh lặp lại intake hoặc gọi AI không cần thiết.

Khởi động:

```powershell
python run_pwa.py
```

Mở `http://127.0.0.1:8000`. Gemini API key nhập từ PWA chỉ được giữ trong RAM
backend và được lấy ra khỏi session store khi job bắt đầu. SQLite không lưu API
key. Dữ liệu project nằm trong `workspace/projects/`; metadata nằm trong
`data/medical_review.db`.

## Human Review Studio v0.9

Khởi động:

```powershell
python run_pwa.py
```

Mở `http://127.0.0.1:8000`, chọn một project v0.8 đã hoàn tất và mở
**Human Review Studio**. Mỗi lần lưu, viết lại section, chuẩn hóa references hoặc
chèn hình sẽ tạo một ReviewSpec version mới. Figure Studio lưu `clip_norm`, hash
nguồn, số trang và PNG 216–300 dpi để có thể tái tạo hình.

Trước khi xuất Word, Preflight kiểm tra placeholder, hình bắt buộc, nguồn hình,
claim nguy cơ cao chưa xác nhận, section chưa duyệt, ngôn ngữ tương đương/không
khác biệt, khoảng liều đảo và khả năng mở lại DOCX. Điểm tương đồng nguồn không
chứng minh tính đúng đắn lâm sàng; bản cuối vẫn phải được chuyên gia duyệt.

## Medical Review App 1.1 RC — Hierarchical Chapter Synthesis

Version `1.1.0-rc.3` processes every text chunk within the configured safety
limit, extracts traceable EvidenceUnits, drafts chapters independently, and
assembles the final ReviewSpec without a final whole-document rewrite. The app
creates `coverage_report.json`, `review_bundle.json`, privacy-safe
`generation_metrics.json`, `language_integrity_report.json`, and
`language_repair_audit.json` beside the DOCX.

RC3 validates Vietnamese at the chapter-plan, chapter-draft, and final ReviewSpec
stages. Failing fields are repaired independently with protected medical-value
fingerprints. DOCX export is blocked unless the final language report is PASSED.
The repair process does not use a local accent dictionary in production and must
not change numbers, units, trial names, acronyms, citations, DOI, PMID, or
EvidenceUnit IDs.

The default safety limit is `MAX_TOTAL_CHUNKS=240`. When a project exceeds this
limit, the pipeline fails explicitly instead of silently dropping source text.
Retrying a project reuses cached chapter plans, evidence chunks, and chapter
drafts. OCR remains outside v1.1.

Release-candidate validation:

```powershell
python -m pytest -q
python .\release_check_cli.py --strict
python .\language_integrity_cli.py .\path\to\medical_review.docx
```

See `RELEASE_PLAN_1.1.0.md` and `ACCEPTANCE_CHECKLIST_1.1.0_RC3.md`.

## Medical Review App 1.0 Stable

Version `1.0.0` is the first stable local-first release. It preserves the core clinical
principle: AI produces validated structured data, users verify sources and
figures, and the fixed renderer creates DOCX.

Run release diagnostics:

```powershell
python release_check_cli.py --strict
```

Start locally:

```powershell
.\scripts\start_app.ps1
```

Start on a trusted LAN with a temporary access token:

```powershell
.\scripts\start_app.ps1 -Lan
```

The application is not a medical device, does not support identifiable patient
records, and must not be exposed directly to the public Internet. Read
`PRIVACY.md`, `SECURITY.md`, `LIMITATIONS.md`, and `DATA_RETENTION.md` before
use.
