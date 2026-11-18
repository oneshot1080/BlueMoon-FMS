"""Automated AST checks enforcing Modular Hexagonal Architecture & DIP boundaries."""

import ast
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2] / "app"
STDLIB_NAMES = frozenset(sys.stdlib_module_names) | {"__future__"}


def _iter_imported_modules(file_path: Path) -> list[str]:
    tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.append(node.module)
    return modules


def _module_owner(rel_parts: tuple[str, ...]) -> str | None:
    if len(rel_parts) >= 2 and rel_parts[0] == "modules":
        return rel_parts[1]
    if len(rel_parts) >= 1 and rel_parts[0] == "shared":
        return "shared"
    return None


def test_domain_layers_have_only_stdlib_and_domain_imports() -> None:
    """Rule 1: domain/ files contain pure Python (no FastAPI, SQLAlchemy, openpyxl, etc.)."""
    violations: list[str] = []
    for py_file in sorted(APP_ROOT.rglob("*.py")):
        rel = py_file.relative_to(APP_ROOT)
        if "domain" not in rel.parts or py_file.name == "__init__.py":
            continue
        owner = _module_owner(rel.parts)
        for mod in _iter_imported_modules(py_file):
            top = mod.split(".")[0]
            if top in STDLIB_NAMES:
                continue
            if mod.startswith("app.shared.domain"):
                continue
            if owner and owner != "shared" and mod.startswith(f"app.modules.{owner}.domain"):
                continue
            violations.append(f"{rel}: forbidden domain import '{mod}'")
    assert not violations, "\n".join(violations)


def test_application_and_inbound_never_import_orm_or_sqlalchemy() -> None:
    """Rule 2: application/ and adapters/inbound/ must never depend on SQLAlchemy or *ORM models."""
    violations: list[str] = []
    for py_file in sorted(APP_ROOT.rglob("*.py")):
        rel = py_file.relative_to(APP_ROOT)
        is_app = "application" in rel.parts
        is_inbound = "adapters" in rel.parts and "inbound" in rel.parts
        if not (is_app or is_inbound):
            continue
        for mod in _iter_imported_modules(py_file):
            top = mod.split(".")[0]
            if top == "sqlalchemy" or mod.endswith(".models") or ".adapters.outbound.models" in mod:
                violations.append(f"{rel}: forbidden ORM/SQLAlchemy import '{mod}'")
            if is_app and top in {"fastapi", "starlette", "pydantic", "openpyxl", "reportlab"}:
                violations.append(f"{rel}: forbidden framework import '{mod}' in application layer")
    assert not violations, "\n".join(violations)


def test_no_cross_module_outbound_adapter_imports_outside_bootstrap_and_pg_repos() -> None:
    """Rule 3: domain, application, and inbound layers never touch another module's outbound."""
    violations: list[str] = []
    for py_file in sorted(APP_ROOT.rglob("*.py")):
        rel = py_file.relative_to(APP_ROOT)
        if (
            "domain" not in rel.parts
            and "application" not in rel.parts
            and "inbound" not in rel.parts
        ):
            continue
        owner = _module_owner(rel.parts)
        for mod in _iter_imported_modules(py_file):
            parts = mod.split(".")
            if len(parts) >= 5 and parts[0] == "app" and parts[1] == "modules":
                target_module = parts[2]
                if target_module != owner and parts[3] == "adapters" and parts[4] == "outbound":
                    violations.append(
                        f"{rel}: cross-module outbound import '{mod}' outside composition root"
                    )
    assert not violations, "\n".join(violations)
