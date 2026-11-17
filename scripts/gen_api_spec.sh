#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "[1/2] Exporting OpenAPI 3.1.0 specification from FastAPI..."
(
  cd "$ROOT_DIR/backend"
  uv run python -c "
import json
from pathlib import Path
from app.main import app

out = Path('$ROOT_DIR/docs/openapi.json')
out.write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(f'Wrote {out} ({len(app.openapi()[\"paths\"])} paths)')
"
)

echo "[2/2] Generating TypeScript API types for Frontend..."
(
  cd "$ROOT_DIR/frontend"
  mkdir -p src/shared/api
  npx openapi-typescript ../docs/openapi.json -o src/shared/api/schema.d.ts
)

echo "Done."
