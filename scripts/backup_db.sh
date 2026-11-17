#!/usr/bin/env bash
set -euo pipefail

# Chạy qua cron lúc 02:00 hằng ngày trên VPS Production (NFR06)
# Yêu cầu đã cài `age` và đặt public key trong AGE_RECIPIENT

BACKUP_DIR="${BACKUP_DIR:-/var/backups/bluemoon}"
DB_CONTAINER="${DB_CONTAINER:-bluemoon_db}"
DB_USER="${POSTGRES_USER:-bluemoon_app}"
DB_NAME="${POSTGRES_DB:-bluemoon_fms}"
AGE_RECIPIENT="${AGE_RECIPIENT:?Phải cung cấp AGE_RECIPIENT public key}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"

mkdir -p "$BACKUP_DIR"
DATE_TAG="$(date +%Y%m%d_%H%M%S)"
OUT_FILE="$BACKUP_DIR/bluemoon_${DATE_TAG}.dump.gz.age"

docker exec "$DB_CONTAINER" pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc \
  | gzip -9 \
  | age -r "$AGE_RECIPIENT" > "$OUT_FILE"

chmod 600 "$OUT_FILE"
find "$BACKUP_DIR" -name "bluemoon_*.dump.gz.age" -type f -mtime +"$RETENTION_DAYS" -delete

echo "[OK] Backup encrypted at $OUT_FILE"
