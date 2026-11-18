# BlueMoon-FMS – Hệ thống Quản lý Thu phí & Dân cư Chung cư

Hệ thống quản lý nội bộ dành cho **Ban Quản trị (`ADMIN`)**, **Tổ trưởng dân phố (`TO_TRUONG`)** và **Kế toán (`KE_TOAN`)** tại Chung cư BlueMoon, xây dựng theo kiến trúc **Modular Hexagonal Monolith**.

---

## 1. Công nghệ & Kiến trúc triển khai

| Thành phần | Công nghệ | Ghi chú |
|---|---|---|
| **Backend API** | FastAPI, Python 3.12 (`uv`), SQLAlchemy 2, Alembic, PyCasbin | Non-root `appuser` (`uid=10001`), read-only container, `cap_drop: ALL` |
| **Database** | PostgreSQL 16 (`postgres:16-alpine`) | 19 bảng nghiệp vụ + `alembic_version`, mạng cô lập `data_net` (`internal: true`) |
| **Frontend & Edge** | React 18, TypeScript, Vite, Ant Design 5, `nginxinc/nginx-unprivileged:1.31-alpine` | Non-root `nginx` (`uid=101`), CSP + security headers, rate limit đăng nhập |
| **Observability** | Prometheus, Grafana 11.3, Loki 3.2, Promtail, `postgres_exporter` | JSON structured logging, cảnh báo & dashboard tại `/grafana/` |
| **Bảo mật & Bí mật** | Docker Secrets (`/run/secrets/*`), Argon2, JWT (HS256 + revocation), AES-GCM/HMAC cho CCCD | Không lưu secret trong `.env` hay git |

### Phân quyền & Tuyến giao diện chính
- **`/`** — Tổng quan theo vai trò (`ADMIN`, `TO_TRUONG`, `KE_TOAN`)
- **`/ho-khau`** — Căn hộ, Hộ khẩu, Nhân khẩu, Đổi chủ hộ / Tách hộ, Import Excel (`TO_TRUONG`; `KE_TOAN` chỉ xem và bị che CCCD)
- **`/tam-tru-vang`** — Đăng ký & gia hạn Tạm trú / Tạm vắng (`TO_TRUONG`)
- **`/thu-phi`** — Khoản thu, Đợt thu, Thu tiền & In/Hủy phiếu thu (`FOR UPDATE` + `Idempotency-Key`), Phương tiện, Chỉ số điện/nước/internet, Nhắc nợ & Xuất Excel/PDF (`KE_TOAN`)
- **`/quan-tri`** — Quản lý tài khoản, Chính sách Casbin, Nhật ký truy cập & **Cài đặt hệ thống** (`ADMIN`)

---

## 2. Cấu trúc thư mục

```text
.
├── backend/              # FastAPI modules (identity, audit, residence, billing, reporting), Alembic, tests/
├── frontend/             # React 18 + Vite + Ant Design SPA
├── infra/
│   ├── nginx/            # Dockerfile unprivileged & cấu hình reverse proxy + CSP
│   ├── grafana/          # Provisioning datasources, dashboards & alerting
│   ├── prometheus/       # Cấu hình scrape api & postgres_exporter
│   ├── loki/ & promtail/ # Thu thập & lưu trữ log container
├── scripts/              # Vận hành, CI cục bộ, khởi tạo secret, backup/restore
├── templates/migration/  # 3 mẫu Excel nhập liệu đầu kỳ (01_CanHo_HoKhau_NhanKhau, 02_PhuongTien, 03_CongNo_TonDauKy)
├── docs/                 # Tài liệu thiết kế (D01–D05) & openapi.json
├── .github/workflows/    # GitHub Actions CI/CD (ci.yml)
└── docker-compose.yml    # Orchestration toàn bộ 8 container
```

---

## 3. Khởi chạy hệ thống

### Thiết lập lần đầu (môi trường mới)
1. Tạo cấu hình không nhạy cảm và bộ Docker Secrets cục bộ (`./secrets/`, quyền `0600`):
   ```bash
   cp .env.example .env
   ./scripts/init_dev_secrets.sh ./secrets
   ```
   *(Chỉnh `.env` để đặt `INITIAL_ADMIN_EMAIL` / `INITIAL_ADMIN_PASSWORD`, cấu hình SMTP nếu cần gửi email thật, và đặt `APP_ENV=production` khi chạy production.)*

2. Khởi chạy toàn bộ 8 container:
   ```bash
   docker compose up -d --build
   ```
   Container `api` tự động chạy `alembic upgrade head`, seed tài khoản quản trị lần đầu (nếu chưa tồn tại) cùng chính sách Casbin và cấu hình mặc định trong DB.

### Vận hành hằng ngày
```bash
docker compose up -d              # Khởi động stack
docker compose ps                 # Kiểm tra trạng thái healthcheck
docker compose logs -f api nginx  # Xem log
docker compose down               # Dừng container (giữ nguyên dữ liệu Postgres/Grafana/Loki/Prometheus)
```

### Địa chỉ truy cập
- **Web App:** `http://127.0.0.1/`
- **API Healthcheck:** `http://127.0.0.1/api/v1/health`
- **Grafana:** `http://127.0.0.1/grafana/` *(user `admin`, mật khẩu trong `./secrets/grafana_admin_password`)*
- **Swagger / OpenAPI Docs:** `http://127.0.0.1/api/docs` *(chỉ bật khi `APP_ENV=development`; tự động trả `404` khi `APP_ENV=production`)*

---

## 4. Kiểm thử & CI/CD

### Chạy CI cục bộ
Script [scripts/ci_local.sh](scripts/ci_local.sh) chạy đầy đủ các cổng kiểm tra trước khi build/deploy:

```bash
# Kiểm tra nhanh mã nguồn, bảo mật tĩnh & build frontend (bỏ qua build Docker image)
./scripts/ci_local.sh --quick

# Chạy toàn bộ pipeline: kiểm tra code + build minimal Docker images + quét CVE bằng Trivy
./scripts/ci_local.sh
```

Bao gồm:
1. **Backend:** `uv run ruff check app tests`, `uvx bandit -r app -ll -q`, `uv run pytest tests/unit`
2. **Frontend:** `npx tsc --noEmit`, `npm run build`
3. **Security Precheck:** `gitleaks` (quét toàn bộ lịch sử commit) và `trivy fs` (`vuln,misconfig,secret` cho lockfile, Dockerfile & Compose)
4. **Image Build & CVE Gate:** Build multi-stage `api` / `nginx` và quét `trivy image --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1`

### GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml))
- Kích hoạt tự động trên `pull_request` và `push` vào `develop` / `main`.
- Chỉ push Docker image lên GHCR (`ghcr.io/<owner>/bluemoon-{api,nginx}`) khi push vào `main` và toàn bộ 4 cổng kiểm tra trên đều đạt.

### Tiện ích khác trong `scripts/`
- `./scripts/gen_api_spec.sh` — Xuất lại `docs/openapi.json` từ FastAPI và sinh kiểu TypeScript (`frontend/src/shared/api/schema.d.ts`).
- `uv run python scripts/generate_migration_templates.py` — Tạo lại các file Excel mẫu trong `templates/migration/`.

---

## 5. Sao lưu, Phục hồi & Checklist Production

### Backup & Restore (mã hóa `age`)
```bash
# Sao lưu PostgreSQL đã nén & mã hóa bằng age public key
AGE_RECIPIENT="age1..." ./scripts/backup_db.sh

# Diễn tập phục hồi & kiểm tra tối thiểu >= 20 bảng + dữ liệu cốt lõi
AGE_IDENTITY=/path/to/age_secret.key ./scripts/restore_db.sh /var/backups/bluemoon/bluemoon_xxx.dump.gz.age
```

### Checklist trước khi mở Production
1. Đặt **`APP_ENV=production`** trong `.env` (tắt `/api/docs`, `/api/redoc`, `/api/openapi.json` và rút gọn phản hồi lỗi `422`).
2. Đặt `INITIAL_ADMIN_PASSWORD` mạnh (hoặc đổi ngay mật khẩu admin sau khi khởi tạo) và xoay toàn bộ bí mật trong `./secrets/`.
3. Cấu hình **TLS/HTTPS** (Let's Encrypt / reverse proxy) trên cổng `443:8443` và chuyển hướng HTTP -> HTTPS.
4. Lập lịch chạy `scripts/backup_db.sh` hằng ngày và kiểm thử phục hồi định kỳ bằng `scripts/restore_db.sh`.

---

## 6. Tài liệu dự án (`docs/`)
- `D01_Thong_tin_chung_du_an.docx` – Tuyên ngôn dự án (Project Charter)
- `D02_Dac_ta_yeu_cau_SRS.docx` – Đặc tả yêu cầu phần mềm (SRS – 20 UC, 19 bảng)
- `D03_Quy_trinh_va_Ke_hoach.docx` – Quy trình Agile–Scrum & Kế hoạch tổng thể
- `D04_Tai_lieu_van_hanh_du_an.docx` – Quy chuẩn vận hành, LGTM & SLA bảo hành
- `D05_Thiet_ke_kien_truc.docx` – Thiết kế kiến trúc Modular Hexagonal Monolith & Bảo mật
- [AGENT.md](AGENT.md) – Quy ước kiến trúc, bảo mật và nhật ký kiểm chứng kỹ thuật
