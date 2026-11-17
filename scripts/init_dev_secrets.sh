#!/usr/bin/env bash
set -euo pipefail

SECRETS_DIR="${1:-./secrets}"
mkdir -p "$SECRETS_DIR"
chmod 700 "$SECRETS_DIR"

gen_b64_32() {
  python3 -c "import os, base64; print(base64.urlsafe_b64encode(os.urandom(32)).decode(), end='')"
}

gen_pass() {
  python3 -c "import secrets, string; chars = string.ascii_letters + string.digits; print(''.join(secrets.choice(chars) for _ in range(24)), end='')"
}

create_if_missing() {
  local name="$1"
  local value="$2"
  local path="$SECRETS_DIR/$name"
  if [[ ! -f "$path" ]]; then
    printf "%s" "$value" > "$path"
    chmod 600 "$path"
    echo "Created secret: $path"
  else
    echo "Exists (skipped): $path"
  fi
}

create_if_missing "cccd_enc_key" "$(gen_b64_32)"
create_if_missing "cccd_hmac_key" "$(gen_b64_32)"
create_if_missing "jwt_secret" "$(gen_b64_32)"
create_if_missing "db_password" "$(gen_pass)"
create_if_missing "grafana_admin_password" "$(gen_pass)"
create_if_missing "smtp_password" "REPLACE_WITH_DEV_SMTP_APP_PASSWORD"

echo "Done. Secrets stored in $SECRETS_DIR (chmod 600, gitignored)."
