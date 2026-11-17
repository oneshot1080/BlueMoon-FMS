#!/usr/bin/env python3
"""Generate the 3 standardized Data Migration Excel templates (UC20 / M2)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.modules.residence.domain.excel_migration import (  # noqa: E402
    TEMPLATE_FILENAMES,
    build_migration_template_bytes,
)


def main() -> None:
    out_dir = ROOT / "templates" / "migration"
    out_dir.mkdir(parents=True, exist_ok=True)
    for kind, filename in TEMPLATE_FILENAMES.items():
        target = out_dir / filename
        target.write_bytes(build_migration_template_bytes(kind))
        print(f"Generated {target}")


if __name__ == "__main__":
    main()
