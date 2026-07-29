"""Điểm khởi chạy của Medical Review App."""

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent


def main() -> None:
    """Khởi động phiên bản nền tảng của ứng dụng."""
    print("Medical Review App")
    print("Phiên bản: 0.1.0")
    print(f"Thư mục dự án: {BASE_DIR}")


if __name__ == "__main__":
    main()
