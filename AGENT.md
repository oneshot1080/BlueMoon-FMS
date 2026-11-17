# AGENT.md – Sổ tay Kiến thức, Quy tắc Phát triển & Tiến độ Dự án BlueMoon-FMS

Tài liệu này là nguồn tham chiếu bắt buộc dành cho mọi lập trình viên và AI Agent khi tham gia thiết kế, lập trình, kiểm thử hoặc vận hành dự án **Phần mềm quản lý thu phí chung cư BlueMoon (`BlueMoon-FMS`)**.

---

## 1. Tổng quan Dự án & Tài liệu Gốc (`docs/`)

- **Mục tiêu:** Xây dựng ứng dụng web nội bộ cho **Ban Quản Trị (`ADMIN`)**, **Tổ trưởng dân phố (`TO_TRUONG`)** và **Kế toán/Thủ quỹ (`KE_TOAN`)** quản lý căn hộ, hộ khẩu, nhân khẩu, tạm trú/tạm vắng, khoản thu, đợt thu gộp, phiếu thu nhiều lần, thu hộ điện/nước/Internet, nhắc nợ email tự động, thống kê và kiểm toán truy cập.
- **Ngoài phạm vi v1.0:** Cổng thanh toán trực tuyến (VietQR/VNPay), ứng dụng/cổng tự tra cứu của cư dân, phát hành hóa đơn điện tử thuế; BQL vận hành không đăng nhập trực tiếp mà cung cấp tệp Excel chỉ số/xe theo mẫu chuẩn.
- **Bộ tài liệu chuẩn hóa (đồng bộ phiên bản mới nhất):**
  - `docs/D01_Thong_tin_chung_du_an.docx` (v1.2 – Tuyên ngôn dự án / Project Charter)
  - `docs/D02_Dac_ta_yeu_cau_SRS.docx` (v1.2 – SRS: 20 Use Case `UC01`–`UC20`, 8 Business Rules `BR01`–`BR08`, `NFR01`–`NFR09`, 19 bảng DB)
  - `docs/D03_Quy_trinh_va_Ke_hoach.docx` (v1.2 – Quy trình Agile-Scrum 14 tuần: `21/09/2026 – 27/12/2026`, mốc `M0`–`M4`, RACI, DoD)
  - `docs/D04_Tai_lieu_van_hanh_du_an.docx` (v1.2 – Document Control, SLA bảo hành 3 tháng, LGTM, Backup & Restore Drill)
  - `docs/D05_Thiet_ke_kien_truc.docx` (v1.0 – Đặc tả Kiến trúc Hệ thống hoàn chỉnh)

---

## 2. Những Quyết định Kiến trúc & Kỹ thuật Bắt buộc Tuân thủ

### 2.1 Kiến trúc Backend: Modular Hexagonal Monolith (`backend/`)
- **Cấu trúc 5 Bounded Contexts:** `identity`, `residence`, `billing`, `reporting`, `audit` + `shared/`. Mỗi module tách rõ 3 lớp: `domain/`, `application/`, `adapters/` (`inbound/` & `outbound/`).
- **Dependency Rule (Bất biến):** Tầng `domain/` viết bằng **Python thuần**, tuyệt đối không import `fastapi`, `sqlalchemy`, `pydantic`, `casbin`, `smtplib` hay `openpyxl`.
- **Giao tiếp liên module:** Chỉ gọi qua Application Ports được nối tại Composition Root (`bootstrap.py`), **cấm** truy vấn chéo trực tiếp vào ORM model SQLAlchemy của module khác.
- **Chiến lược Anti-Overengineering:** Không dựng Redis, Celery/RabbitMQ, HashiCorp Vault hay Alertmanager riêng.

### 2.2 Cơ sở dữ liệu PostgreSQL 16 (19 Bảng chuẩn hóa)
- **Bảo toàn dữ liệu:** Toàn bộ khóa ngoại dùng `ON DELETE RESTRICT`. Cấm xóa vật lý nhân khẩu (`BR05`), khoản thu, đợt thu, phiếu thu (`BR04`). Tiền tệ VNĐ dùng `NUMERIC(14,0)` (sai lệch bằng 0 VNĐ); thời gian dùng `TIMESTAMPTZ`.
- **19 bảng gồm:** `TAI_KHOAN`, `CAN_HO`, `HO_KHAU`, `LICH_SU_HO_KHAU`, `NHAN_KHAU`, `TAM_TRU_TAM_VANG`, `PHUONG_TIEN`, `CHI_SO_DICH_VU`, `KHOAN_THU`, `BANG_GIA_BAC_THANG`, `DOT_THU`, `DOT_THU_KHOAN_THU`, `CONG_NO_HO_KHAU`, `PHIEU_THU`, `CHI_TIET_PHIEU_THU`, `LICH_SU_NHAC_NO`, `NHAT_KY_TRUY_CAP` + 2 bảng bảo mật mở rộng: `PHIEN_DANG_NHAP` và `CASBIN_RULE`.
- **Các quy tắc schema bắt buộc:**
  1. `HO_KHAU`: Partial Unique Index trên `can_ho_id WHERE trang_thai = 'HIEU_LUC'`; `chu_ho_id` là `DEFERRABLE INITIALLY DEFERRED`. Mã hộ khẩu: hộ đầu tiên `HK-<ma_can_ho>`, hộ mới sau khi hộ cũ `DA_DONG` dùng `HK-<ma_can_ho>-<stt>`. Nghiệp vụ `TACH_HO` bắt buộc chọn căn hộ đích đang `TRONG` (`BR01`).
  2. `KHOAN_THU` & `CHI_SO_DICH_VU`: Khi `cach_tinh = 'THEO_CHI_SO'`, bắt buộc `KHOAN_THU.loai_dich_vu` (`DIEN`/`NUOC`/`INTERNET`) và `DOT_THU.ky_thang NOT NULL`. Cột `BANG_GIA_BAC_THANG.doi_tuong` dùng chung cho loại xe và tên gói Internet (`CHI_SO_DICH_VU.ghi_chu_goi`).
  3. `CHI_TIET_PHIEU_THU`: `cong_no_id` cho phép `NULL` (cho khoản đóng góp `TU_NGUYEN`), bắt buộc có `khoan_thu_id NOT NULL`.
  4. `TAM_TRU_TAM_VANG`: Người thuê căn hộ dài hạn phải tạo bản ghi `NHAN_KHAU` (`trang_thai = 'TAM_TRU'`) gắn với hộ khẩu căn hộ đó để thống kê dân cư `UC15` đầy đủ độ tuổi/giới tính.

### 2.3 Kiểm soát Đồng thời & Giao dịch Tài chính
- **Ordered Pessimistic Locking:** Thu tiền (`UC10`) và hủy phiếu (`UC19`) phải khóa các dòng `CONG_NO_HO_KHAU` bằng `SELECT ... ORDER BY id ASC FOR UPDATE` để triệt tiêu deadlock.
- **Idempotency & Atomic Sequence:** `PHIEU_THU.idempotency_key` (`UNIQUE NULL`) nhận UUIDv4 từ Frontend để chống bấm đúp; mã `PT-YYYYMM-XXXX` sinh atomic trong transaction.
- **Unit of Work (`UnitOfWorkPort`):** Mọi thao tác ghi DB + ghi `NHAT_KY_TRUY_CAP` nằm trong cùng 1 ACID transaction. Mọi I/O ngoài (gửi SMTP, xuất log, cập nhật metrics) chỉ chạy **sau khi `commit()`**.
- **Khóa sổ đợt (`DA_KHOA`):** Đóng băng hoàn toàn kỳ kế toán; khi thu nợ cũ (`UC10`) hoặc hủy phiếu (`UC19`), hệ thống phải kiểm tra tất cả các đợt liên quan trong `CHI_TIET_PHIEU_THU` đều chưa `DA_KHOA`.

### 2.4 Bảo mật, Mã hóa CCCD & Quản lý Khóa (NĐ 13/2023/NĐ-CP)
- **Phiên & Khóa đăng nhập:** Argon2 password hash; khóa 15 phút nếu sai `>= 5` lần; kiểm tra idle timeout 30 phút & thu hồi phiên tức thì qua bảng `PHIEN_DANG_NHAP` (chỉ cập nhật `last_activity_at` khi độ lệch `>= 2` phút).
- **Phân quyền PyCasbin:** Lưu rule `p` và gán vai trò `g(user_id, role)` trong bảng `CASBIN_RULE` qua `casbin-sqlalchemy-adapter` (không dùng `policy.csv` trên container filesystem).
- **Bảo vệ cột CCCD (`NHAN_KHAU` & `TAM_TRU_TAM_VANG`):**
  - Mã hóa cột bằng **AES-256-GCM** (`so_cccd_enc`, prefix key versioning `v1:`) + **Blind Index HMAC-SHA256** (`so_cccd_hmac` dùng cho Partial Unique Index) + `so_cccd_last4` (index tìm kiếm `<= 2 giây`).
  - **Fail-safe Masking:** Response DTO mặc định che `********1234`; chỉ duy nhất vai trò `TO_TRUONG` xem chi tiết nhân khẩu mới giải mã `so_cccd_enc`.
  - **Log Scrubber (`loki_json.py`):** Tự động redact chuỗi 12 số CCCD và JWT Bearer token trước khi in JSON log ra stdout và trước khi ghi `NHAT_KY_TRUY_CAP.du_lieu_thay_doi`.
- **Quản lý Khóa bí mật (Docker Secrets):** Tuyệt đối không đặt mật khẩu DB, JWT secret, khóa CCCD hay SMTP password trong `.env` hay `environment:`. Trên VPS đọc từ `/etc/bluemoon/secrets` (`0400`) mount vào `/run/secrets/*` (dev local dùng `./secrets/` đã gitignore). Bộ khóa dự phòng mã hóa bằng `SOPS/age`.

### 2.5 Xử lý nền, In ấn, Frontend & Hạ tầng LGTM
- **Nhắc nợ hàng loạt (`UC13`):** Dùng PostgreSQL Outbox (`LICH_SU_NHAC_NO.trang_thai = 'DANG_CHO'`) + `FastAPI BackgroundTasks` + rate-limit (quota mặc định `<= 300 thư/ngày`).
- **In & Xuất báo cáo:** Sprint 3 (`UC10`) dùng HTML/CSS `@media print` trên ReactJS; Sprint 4 (`UC16`) dùng `openpyxl` (.xlsx) và `ReportLab` (.pdf thuần Python).
- **Frontend (`frontend/`):** React 18 + Vite + TypeScript + Ant Design 5 (`locale vi_VN`) + TanStack Query v5 + `openapi-typescript`. Giao diện 100% tiếng Việt, ngày `dd/MM/yyyy`, cảnh báo trước khi hết phiên 30 phút.
- **Triển khai & Giám sát (VPS 2 vCPU / 4 GB RAM):**
  - 8 container (`nginx`, `api`, `db`, `promtail`, `loki`, `prometheus`, `postgres_exporter`, `grafana`), tổng `mem_limit ~2.6 GB`.
  - 3 mạng Docker: `edge_net`, `internal_net`, `data_net` (`internal: true`). Chỉ `nginx` mở 80/443 (TLS 1.3 trên prod); Grafana phục vụ qua `/grafana/` và bắt buộc đăng nhập; Grafana Unified Alerting bắn webhook Discord (`<= 1 phút`).
  - Backup `02:00` hằng ngày (`pg_dump -Fc | gzip | age`, giữ 30 bản) + Restore Drill hằng tháng.

---

## 3. Quyết định & Quy tắc do Chủ Dự án Đặt ra Trong Quá trình Phát triển

1. **Chuẩn đặt tên & đồng bộ tài liệu:**
   - Toàn bộ tài liệu dùng mã `D01`–`D05` (số `0`, không dùng chữ `O`) đặt trong `docs/` theo mẫu `D0x_<Ten_tai_lieu>.docx`.
   - Mọi thay đổi thiết kế phải được audit chéo trên toàn bộ `D01`–`D05` để bảo đảm **không có xung đột** giữa đặc tả nghiệp vụ, schema CSDL, API, bảo mật và kế hoạch vận hành.
   - Sử dụng `wordcraft-cli` để đọc, chỉnh sửa, kiểm tra và render `--strict` các tệp `.docx`.
2. **Quy chuẩn Git & Commit:**
   - **Commit message bắt buộc viết bằng tiếng Anh** theo chuẩn Conventional Commits kèm mã story (ví dụ: `feat(BM-01): ...`, `fix(BM-10): ...`).
   - Nhánh chính gồm `main` (production) và `develop` (tích hợp); cấm push trực tiếp lên `main`/`develop` khi phát triển tính năng (dùng `feature/<ma>-<ten>`, `bugfix/<ma>`, `release/x.y`).
   - Tuyệt đối không commit `.env`, `secrets/`, khóa bí mật, dữ liệu CCCD thật hoặc thư mục `.agents/`.
3. **Tổ chức công cụ/skill cục bộ:**
   - Mọi skill hỗ trợ (`impeccable`, `webapp-testing`, ...) được gom chung về `.agents/skills/` và đã khai báo loại trừ trong `.gitignore`.
4. **Quy chuẩn Chất lượng & DoD:**
   - Mỗi User Story chia nhỏ `<= 5 SP`.
   - Mọi thay đổi code phải vượt qua CI: `ruff check`, `pytest` (độ bao phủ tầng `domain` & `service >= 70%`), `tsc -b && vite build`.

---

## 4. Tiến độ Dự án (Cập nhật ngày 17/11/2026)

| Giai đoạn / Hạng mục | Trạng thái | Chi tiết thực tế & Kiểm chứng |
| :--- | :--- | :--- |
| **Định hướng & Tài liệu (`D01`–`D05`)** | **Hoàn thành** | Đã chuẩn hóa tên `D01`–`D05` trong `docs/`, audit sạch xung đột, phát hành `D05_Thiet_ke_kien_truc.docx` v1.0 và nâng cấp `D01`–`D04` lên v1.2. |
| **Sprint 0: Khởi tạo khung & Hạ tầng (`BM-01`)** | **Hoàn thành** | Commit `b2d06e0` trên `main` & `develop`. Đã dựng `docker-compose.yml` (8 container, 3 mạng, `docker compose config` hợp lệ), `infra/` (Nginx, LGTM, Promtail, postgres_exporter), `scripts/init_dev_secrets.sh` & `backup_db.sh`, `.github/workflows/ci.yml`, `backend/` Modular Hexagonal + Alembic **19 bảng** + seed, `frontend/` React 18 + Ant Design 5. Đã pass: `ruff check` (0 lỗi), `pytest tests/unit` (**10/10 passed**, 90% domain coverage), `alembic upgrade head --sql` (đủ 19 bảng), `tsc -b && vite build` thành công. |
| **Sprint 1: Identity, Audit & Hộ khẩu (`UC01`–`UC04`, `UC18`)** | **Hoàn thành** | Đã hiện thực hóa `identity` (JWT + `PHIEN_DANG_NHAP` idle 30p & thu hồi tức thì, khóa 15p sau 5 lần sai, đổi mật khẩu, quản lý user & `CASBIN_RULE` đa worker), `audit` (`NHAT_KY_TRUY_CAP` append-only + `sanitize_audit_payload`), `residence` (Căn hộ, Hộ khẩu `HK-<ma_can_ho>`, `DEFERRABLE` `chu_ho_id`, `DOI_CHU_HO`, `TACH_HO`, mã hóa/che CCCD theo vai trò) và giao diện `SC01`, `SC03`–`SC04`, `SC12`. Đã pass: `ruff check` (0 lỗi), `pytest` (**12/12 passed** gồm E2E trên PostgreSQL 16 thật, 91% domain coverage), `tsc -b && vite build`. |
| **Sprint 2: Nhân khẩu, Tạm trú/vắng & Template Migration (`UC05`–`UC07`, `UC15`, `UC20`)** | **Hoàn thành** | Đã hiện thực hóa `residence` (`NHAN_KHAU` mã hóa AES-256-GCM + HMAC + `last4` + BR05 không xóa vật lý, `TAM_TRU_TAM_VANG` gồm người thuê dài hạn + gia hạn + lọc sắp hết hạn, tra cứu 4 số cuối CCCD & thống kê dân cư `UC15`, import Excel `dry_run` + phát hành 3 mẫu `templates/migration/*.xlsx`), giao diện `SC02`, `SC03`–`SC04`, `SC05`, và đồng bộ `openapi.json` + `schema.d.ts`. Đã pass: `ruff check app tests` (0 lỗi), `pytest` (**16/16 passed** gồm E2E PostgreSQL 16, **83%** coverage tổng / **85–92%** domain), `tsc --noEmit && vite build`, `impeccable detect` (`[]`). |
| **Sprint 3: Lõi Tài chính Thu phí (`UC08`–`UC10`, `UC19`)** | **Hoàn thành** | Đã hiện thực hóa `billing` (`KHOAN_THU` & `BANG_GIA_BAC_THANG` không xóa vật lý `BR04`, `DOT_THU` gộp khoản + snapshot đơn giá `BR07` + sinh `CONG_NO_HO_KHAU` cho khoản `BAT_BUOC` `BR03`, `PHIEU_THU` nộp nhiều lần khóa hàng `SELECT ... FOR UPDATE` + `Idempotency-Key` + ưu tiên trừ nợ cũ + đóng góp tự nguyện, hủy phiếu `UC19` hoàn trả công nợ, khóa sổ `DA_KHOA`), đồng bộ `openapi.json` (`30 paths`) + `schema.d.ts`, và giao diện `SC06`–`SC08` (`/thu-phi`) kèm mẫu in `@media print`. |
| **Sprint 4: Phương tiện, Chỉ số, Outbox Nhắc nợ, Báo cáo & Alert (`UC11`–`UC14`, `UC16`–`UC17`)** | **Hoàn thành** | Đã hiện thực hóa `PHUONG_TIEN` & `CHI_SO_DICH_VU` (CRUD + Import Excel `dry_run`), `reporting` (thống kê thu phí `UC14`, Outbox nhắc nợ `LICH_SU_NHAC_NO` qua `BackgroundTasks` có rate-limit & quota `<= 300/ngày`, Export Excel `openpyxl` & PDF `ReportLab`), Import công nợ tồn đầu kỳ (`UC20`), Grafana provisioning (`bluemoon_ops.json` + Discord Unified Alerting), đồng bộ `openapi.json` (`42 paths`) + `schema.d.ts`, và giao diện `SC02` (Kế toán), `SC07` (Nhắc nợ/Xuất báo cáo/Tồn đầu kỳ), `SC09` (Phương tiện & Chỉ số). |
| **Tuần T13–T14: UAT, Data Migration & Bàn giao `v1.0.0`** | **Đang thực hiện (Sẵn sàng Release)** | Đã dựng thành công stack 8 container `docker compose` (`nginx`, `api`, `db`, `loki`, `promtail`, `prometheus`, `postgres_exporter`, `grafana`), chạy UAT trình duyệt & Dry-run/Import bộ 3 file Excel mẫu qua Nginx (`http://127.0.0.1/`), bổ sung `scripts/restore_db.sh` và diễn tập Backup/Restore `age` toàn vẹn 20 bảng. Còn lại: chốt tài liệu vận hành & gắn tag `v1.0.0` lên `main`. |
