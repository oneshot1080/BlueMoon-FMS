#!/usr/bin/env bash
set -euo pipefail

# Local mirror of .github/workflows/ci.yml.
# Usage:
#   ./scripts/ci_local.sh          # Run all CI gates + build & scan Docker images
#   ./scripts/ci_local.sh --quick  # Run Stage 1 code/security/test gates only

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TRIVY_CACHE_DIR="${TRIVY_CACHE_DIR:-$HOME/.cache/trivy}"
SANDBOX_IMAGE="ghcr.io/usestrix/strix-sandbox:1.4.1"
SKIP_IMAGES=false

if [[ "${1:-}" == "--quick" ]]; then
  SKIP_IMAGES=true
elif [[ -n "${1:-}" ]]; then
  echo "Usage: $0 [--quick]" >&2
  exit 2
fi

TMP_DIR=""
cleanup() {
  if [[ -n "$TMP_DIR" && -d "$TMP_DIR" ]]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT

has_local_image() {
  docker image inspect "$1" >/dev/null 2>&1
}

run_gitleaks() {
  if command -v gitleaks >/dev/null 2>&1; then
    gitleaks detect --source "$ROOT_DIR" --no-banner --redact
  elif has_local_image "$SANDBOX_IMAGE"; then
    docker run --rm --entrypoint gitleaks \
      -v "$ROOT_DIR:/repo:ro" \
      "$SANDBOX_IMAGE" detect --source /repo --no-banner --redact
  else
    docker run --rm \
      -v "$ROOT_DIR:/repo:ro" \
      ghcr.io/gitleaks/gitleaks:v8.30.1 detect --source /repo --no-banner --redact
  fi
}

run_trivy_fs() {
  mkdir -p "$TRIVY_CACHE_DIR"
  if command -v trivy >/dev/null 2>&1; then
    trivy fs "$ROOT_DIR" \
      --scanners vuln,misconfig,secret \
      --severity HIGH,CRITICAL \
      --ignore-unfixed \
      --skip-dirs "$ROOT_DIR/.agents,$ROOT_DIR/.venv,$ROOT_DIR/backend/.venv,$ROOT_DIR/frontend/node_modules,$ROOT_DIR/secrets" \
      --exit-code 1
  elif has_local_image "$SANDBOX_IMAGE"; then
    docker run --rm --entrypoint trivy \
      -v "$TRIVY_CACHE_DIR:/home/pentester/.cache" \
      -v "$ROOT_DIR:/workspace:ro" \
      "$SANDBOX_IMAGE" fs /workspace \
      --scanners vuln,misconfig,secret \
      --severity HIGH,CRITICAL \
      --ignore-unfixed \
      --skip-dirs /workspace/.agents,/workspace/.venv,/workspace/backend/.venv,/workspace/frontend/node_modules,/workspace/secrets \
      --skip-version-check \
      --exit-code 1
  else
    docker run --rm \
      -v "$TRIVY_CACHE_DIR:/root/.cache" \
      -v "$ROOT_DIR:/workspace:ro" \
      aquasec/trivy:latest fs /workspace \
      --scanners vuln,misconfig,secret \
      --severity HIGH,CRITICAL \
      --ignore-unfixed \
      --skip-dirs /workspace/.agents,/workspace/.venv,/workspace/backend/.venv,/workspace/frontend/node_modules,/workspace/secrets \
      --exit-code 1
  fi
}

run_trivy_image() {
  local image="$1"
  mkdir -p "$TRIVY_CACHE_DIR"
  if command -v trivy >/dev/null 2>&1; then
    trivy image --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 "$image"
  elif has_local_image "$SANDBOX_IMAGE"; then
    # Shared inside ROOT_DIR (not /tmp) to satisfy Docker Desktop mount sharing,
    # and exported as .tar because strix-sandbox runs non-root without docker.sock access.
    TMP_DIR="$ROOT_DIR/.ci_trivy_tmp"
    mkdir -p "$TMP_DIR"
    local tar_name
    tar_name="$(echo "$image" | tr '/:' '__').tar"
    docker save "$image" -o "$TMP_DIR/$tar_name"
    docker run --rm --entrypoint trivy \
      -v "$TRIVY_CACHE_DIR:/home/pentester/.cache" \
      -v "$TMP_DIR:/scan:ro" \
      "$SANDBOX_IMAGE" image \
      --input "/scan/$tar_name" \
      --severity HIGH,CRITICAL \
      --ignore-unfixed \
      --skip-version-check \
      --exit-code 1
    rm -rf "$TMP_DIR"
    TMP_DIR=""
  else
    docker run --rm \
      -v "$TRIVY_CACHE_DIR:/root/.cache" \
      -v /var/run/docker.sock:/var/run/docker.sock:ro \
      aquasec/trivy:latest image \
      --severity HIGH,CRITICAL \
      --ignore-unfixed \
      --exit-code 1 \
      "$image"
  fi
}

echo "=== [1/4] Backend: Ruff, Architecture Policy, Bandit SAST & Unit Tests ==="
(
  cd "$ROOT_DIR/backend"
  uv run ruff check app tests scripts
  uv run python scripts/check_architecture.py
  uvx bandit -r app -ll -q
  uv run pytest tests/unit --cov=app/shared/domain --cov=app/modules --cov-report=term-missing
)

echo "=== [2/4] Frontend: TypeScript, ESLint Boundaries & Production Build ==="
TSBUILDINFO_CLEAN=false
if git -C "$ROOT_DIR" diff --quiet -- frontend/tsconfig.tsbuildinfo 2>/dev/null; then
  TSBUILDINFO_CLEAN=true
fi
(
  cd "$ROOT_DIR/frontend"
  npx tsc --noEmit
  npm run lint
  npm run build
)
if [[ "$TSBUILDINFO_CLEAN" == true ]]; then
  git -C "$ROOT_DIR" checkout -- frontend/tsconfig.tsbuildinfo 2>/dev/null || true
fi

echo "=== [3/4] Security Precheck: Gitleaks & Trivy FS/IaC ==="
run_gitleaks
run_trivy_fs

if [[ "$SKIP_IMAGES" == true ]]; then
  echo "=== [4/4] Skipped Docker image build & Trivy image scan (--quick) ==="
  echo "[OK] Quick local CI gates passed."
  exit 0
fi

echo "=== [4/4] Docker: Build Minimal Images & Scan CVEs ==="
docker compose -f "$ROOT_DIR/docker-compose.yml" build api nginx
run_trivy_image "bluemoon-api:latest"
run_trivy_image "bluemoon-nginx:latest"

echo "[OK] Full local CI pipeline passed."
