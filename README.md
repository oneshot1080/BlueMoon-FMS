# BlueMoon-FMS – Phần mềm Quản lý Thu phí Chung cư

Hệ thống web nội bộ dành cho Ban Quản Trị (BQT), Tổ trưởng dân phố và Kế toán chung cư BlueMoon.

## Tài liệu dự án (`docs/`)
- `D01_Thong_tin_chung_du_an.docx` – Tuyên ngôn dự án (Project Charter)
- `D02_Dac_ta_yeu_cau_SRS.docx` – Đặc tả yêu cầu phần mềm (SRS – 20 UC, 19 bảng)
- `D03_Quy_trinh_va_Ke_hoach.docx` – Quy trình Agile–Scrum & Kế hoạch tổng thể
- `D04_Tai_lieu_van_hanh_du_an.docx` – Quy chuẩn vận hành, LGTM & SLA bảo hành
- `D05_Thiet_ke_kien_truc.docx` – Thiết kế kiến trúc Modular Hexagonal Monolith & Bảo mật

## Khởi chạy môi trường phát triển (Sprint 0)

1. Tạo `.env` (chỉ chứa cấu hình không nhạy cảm) và bộ Docker Secrets cục bộ:
   ```bash
   cp .env.example .env
   ./scripts/init_dev_secrets.sh ./secrets
   ```
2. Khởi chạy toàn bộ 8 container (`nginx`, `api`, `db`, `promtail`, `loki`, `prometheus`, `postgres_exporter`, `grafana`):
   ```bash
   docker compose up -d --build
   ```
3. Kiểm thử Backend & Frontend cục bộ:
   ```bash
   cd backend && uv run ruff check app tests && uv run pytest tests/unit
   cd ../frontend && npm run build
   ```
