#!/usr/bin/env bash
set -euo pipefail

# Diễn tập phục hồi CSDL BlueMoon-FMS từ bản backup mã hóa .dump.gz.age (NFR06 / T13-T14)
# Cách dùng:
#   AGE_IDENTITY=/path/to/age_secret.key ./scripts/restore_db.sh /var/backups/bluemoon/bluemoon_xxx.dump.gz.age

BACKUP_FILE="${1:?Phải truyền đường dẫn tệp backup .dump.gz.age}"
AGE_IDENTITY="${AGE_IDENTITY:?Phải cung cấp AGE_IDENTITY (private key giải mã age)}"
DB_CONTAINER="${DB_CONTAINER:-bluemoon_db}"
DB_USER="${POSTGRES_USER:-bluemoon_app}"
DB_NAME="${POSTGRES_DB:-bluemoon_fms}"

if [ ! -f "$BACKUP_FILE" ]; then
  echo "[ERROR] Không tìm thấy tệp backup: $BACKUP_FILE" >&2
  exit 1
fi

echo "[1/3] Giải mã $BACKUP_FILE và phục hồi vào container $DB_CONTAINER ($DB_NAME)..."
age -d -i "$AGE_IDENTITY" "$BACKUP_FILE" \
  | gzip -dc \
  | docker exec -i "$DB_CONTAINER" pg_restore -U "$DB_USER" -d "$DB_NAME" --clean --if-exists --no-owner --no-privileges

echo "[2/3] Kiểm tra số lượng bảng trong schema public (yêu cầu >= 19 bảng + alembic_version)..."
TABLE_COUNT="$(docker exec "$DB_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -tAc \
  "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE';")"
echo "      Tổng số bảng hiện có: $TABLE_COUNT"
if [ "$TABLE_COUNT" -lt 20 ]; then
  echo "[ERROR] Số bảng sau restore ($TABLE_COUNT) nhỏ hơn mức tối thiểu (19 bảng nghiệp vụ + alembic_version)!" >&2
  exit 1
fi

echo "[3/3] Kiểm tra nhanh bản ghi cốt lõi (TAI_KHOAN, CASBIN_RULE)..."
docker exec "$DB_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -c \
  "SELECT (SELECT COUNT(*) FROM \"TAI_KHOAN\") AS tai_khoan, (SELECT COUNT(*) FROM \"CASBIN_RULE\") AS casbin_rules;"

echo "[OK] Restore Drill hoàn tất thành công."
