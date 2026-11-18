"""Two-tier Modular Hexagonal Architecture & SOLID fitness checker for backend/app."""

from __future__ import annotations

import argparse
import ast
import json
import os
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Severity = Literal["error", "warning"]

STDLIB_NAMES = frozenset(sys.stdlib_module_names) | {"__future__"}
ORM_AND_DB_TOP = frozenset({"sqlalchemy", "alembic"})
FRAMEWORK_TOP = frozenset(
    {"fastapi", "starlette", "pydantic", "pydantic_settings", "openpyxl", "reportlab", "casbin"}
)
DEFAULT_MAX_LINES = 400
DEFAULT_MAX_INIT_PARAMS = 8
DEFAULT_MAX_BRANCHES = 14

_BRANCH_NODES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.With, ast.Try)


@dataclass(frozen=True)
class Violation:
    severity: Severity
    rule: str
    file: str
    line: int
    message: str


@dataclass(frozen=True)
class _ImportRef:
    module: str
    line: int


def _iter_imports(tree: ast.AST) -> list[_ImportRef]:
    refs: list[_ImportRef] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                refs.append(_ImportRef(module=alias.name, line=node.lineno))
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            refs.append(_ImportRef(module=node.module, line=node.lineno))
    return refs


def _module_owner(rel_parts: tuple[str, ...]) -> str | None:
    if len(rel_parts) >= 2 and rel_parts[0] == "modules":
        return rel_parts[1]
    if len(rel_parts) >= 1 and rel_parts[0] == "shared":
        return "shared"
    return None


def _is_orm_import(mod: str, top: str) -> bool:
    return top in ORM_AND_DB_TOP or mod.endswith(".models") or ".adapters.outbound.models" in mod


def _is_outbound_adapter(parts: list[str]) -> bool:
    return (
        len(parts) >= 5
        and parts[0] == "app"
        and parts[1] == "modules"
        and parts[3] == "adapters"
        and parts[4] == "outbound"
    )


def _count_branches(func_node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    branches = 1
    for node in ast.walk(func_node):
        if isinstance(node, _BRANCH_NODES):
            branches += 1
        elif isinstance(node, ast.BoolOp):
            branches += len(node.values) - 1
    return branches


def _load_baseline(baseline_path: Path | None) -> set[str]:
    if baseline_path is None or not baseline_path.exists():
        return set()
    data = json.loads(baseline_path.read_text(encoding="utf-8"))
    return set(data.get("allowed_cross_module_outbound", []))


def _check_file_imports(
    *,
    rel_posix: str,
    rel_parts: tuple[str, ...],
    owner: str | None,
    refs: list[_ImportRef],
    baseline_outbound: set[str],
    module_edges: dict[str, set[str]],
) -> list[Violation]:
    out: list[Violation] = []
    is_domain = "domain" in rel_parts and not rel_posix.endswith("/__init__.py")
    is_ports = len(rel_parts) >= 2 and rel_parts[-2:] == ("application", "ports.py")
    is_app = "application" in rel_parts and not is_ports
    is_inbound = "adapters" in rel_parts and "inbound" in rel_parts
    is_outbound = "adapters" in rel_parts and "outbound" in rel_parts

    for ref in refs:
        mod = ref.module
        top = mod.split(".")[0]
        parts = mod.split(".")
        is_mod_import = len(parts) >= 3 and parts[0] == "app" and parts[1] == "modules"
        target_mod = parts[2] if is_mod_import else None
        is_cross = bool(owner and owner != "shared" and target_mod and target_mod != owner)

        if (
            is_cross
            and owner
            and target_mod
            and not (
                is_inbound and mod.startswith("app.modules.identity.adapters.inbound.dependencies")
            )
        ):
            module_edges[owner].add(target_mod)

        if is_domain:
            allowed = (
                top in STDLIB_NAMES
                or mod.startswith("app.shared.domain")
                or (owner not in (None, "shared") and mod.startswith(f"app.modules.{owner}.domain"))
            )
            if not allowed:
                out.append(
                    Violation(
                        "error",
                        "DOMAIN_PURE",
                        rel_posix,
                        ref.line,
                        f"Pure domain cannot import '{mod}'.",
                    )
                )
            continue

        if is_ports:
            allowed = (
                top in STDLIB_NAMES
                or mod.startswith("app.shared.domain")
                or mod.startswith("app.shared.application")
                or (owner not in (None, "shared") and mod.startswith(f"app.modules.{owner}.domain"))
            )
            if not allowed:
                out.append(
                    Violation(
                        "error",
                        "PORT_INWARD_ONLY",
                        rel_posix,
                        ref.line,
                        f"Port contract cannot depend outward or on adapters/frameworks ('{mod}').",
                    )
                )
            continue

        if is_app:
            if _is_orm_import(mod, top) or top in FRAMEWORK_TOP or ".adapters." in mod:
                out.append(
                    Violation(
                        "error",
                        "APP_ORM_FREE",
                        rel_posix,
                        ref.line,
                        f"Application layer cannot import ORM/framework/adapter '{mod}'.",
                    )
                )
            elif is_cross:
                out.append(
                    Violation(
                        "error",
                        "MODULE_ISOLATION",
                        rel_posix,
                        ref.line,
                        f"Application cannot import directly from module '{target_mod}' ('{mod}').",
                    )
                )
            continue

        if is_inbound:
            if _is_orm_import(mod, top):
                out.append(
                    Violation(
                        "error",
                        "INBOUND_NO_ORM",
                        rel_posix,
                        ref.line,
                        f"Inbound adapter cannot import ORM/SQLAlchemy '{mod}'.",
                    )
                )
            elif is_cross and _is_outbound_adapter(parts):
                out.append(
                    Violation(
                        "error",
                        "INBOUND_NO_CROSS_OUTBOUND",
                        rel_posix,
                        ref.line,
                        f"Inbound adapter cannot import other module's outbound '{mod}'.",
                    )
                )
            elif _is_outbound_adapter(parts):
                out.append(
                    Violation(
                        "warning",
                        "INBOUND_TO_OUTBOUND_DIRECT",
                        rel_posix,
                        ref.line,
                        f"Inbound imports outbound '{mod}' directly; prefer DI port/facade.",
                    )
                )
            continue

        if is_outbound and is_cross and _is_outbound_adapter(parts):
            severity: Severity = "warning" if rel_posix in baseline_outbound else "error"
            hint = (
                "baseline-allowed SQL read coupling"
                if severity == "warning"
                else "unregistered cross-module outbound import"
            )
            out.append(
                Violation(
                    severity,
                    "CROSS_MODULE_OUTBOUND",
                    rel_posix,
                    ref.line,
                    f"Cross-module outbound import '{mod}' ({hint}).",
                )
            )
    return out


def _check_structural_smells(
    *,
    rel_posix: str,
    rel_parts: tuple[str, ...],
    line_count: int,
    tree: ast.AST,
    max_lines: int,
    max_init_params: int,
    max_branches: int,
) -> list[Violation]:
    if rel_parts[0] not in {"modules", "shared"}:
        return []
    out: list[Violation] = []
    if line_count > max_lines:
        out.append(
            Violation(
                "warning",
                "FILE_SIZE_BUDGET",
                rel_posix,
                1,
                f"File has {line_count} lines (soft budget {max_lines}); consider SRP split.",
            )
        )
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == "__init__":
                    params = len(item.args.args) + len(item.args.kwonlyargs) - 1
                    if params > max_init_params:
                        out.append(
                            Violation(
                                "warning",
                                "OVER_INJECTION",
                                rel_posix,
                                item.lineno,
                                f"{node.name}.__init__ injects {params} params "
                                f"(budget {max_init_params}); split facade/service.",
                            )
                        )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            branches = _count_branches(node)
            if branches > max_branches:
                out.append(
                    Violation(
                        "warning",
                        "BRANCH_COMPLEXITY_BUDGET",
                        rel_posix,
                        node.lineno,
                        f"{node.name}() branch complexity is {branches} (budget {max_branches}).",
                    )
                )
    return out


def _find_module_cycles(edges: dict[str, set[str]]) -> list[list[str]]:
    visited: set[str] = set()
    stack: list[str] = []
    on_stack: set[str] = set()
    cycles: list[list[str]] = []

    def dfs(node: str) -> None:
        visited.add(node)
        on_stack.add(node)
        stack.append(node)
        for nxt in sorted(edges.get(node, set())):
            if nxt not in visited:
                dfs(nxt)
            elif nxt in on_stack:
                idx = stack.index(nxt)
                cycles.append([*stack[idx:], nxt])
        stack.pop()
        on_stack.remove(node)

    for m in sorted(edges):
        if m not in visited:
            dfs(m)
    return cycles


def analyze_architecture(
    app_root: Path,
    *,
    baseline_path: Path | None = None,
    max_lines: int = DEFAULT_MAX_LINES,
    max_init_params: int = DEFAULT_MAX_INIT_PARAMS,
    max_branches: int = DEFAULT_MAX_BRANCHES,
) -> list[Violation]:
    """Analyze backend Python sources for hexagonal boundary errors and SOLID warnings."""
    baseline_outbound = _load_baseline(baseline_path)
    violations: list[Violation] = []
    module_edges: dict[str, set[str]] = defaultdict(set)

    for py_file in sorted(app_root.rglob("*.py")):
        rel = py_file.relative_to(app_root)
        rel_posix = rel.as_posix()
        rel_parts = rel.parts
        owner = _module_owner(rel_parts)
        text = py_file.read_text(encoding="utf-8")
        tree = ast.parse(text, filename=str(py_file))
        refs = _iter_imports(tree)

        violations.extend(
            _check_file_imports(
                rel_posix=rel_posix,
                rel_parts=rel_parts,
                owner=owner,
                refs=refs,
                baseline_outbound=baseline_outbound,
                module_edges=module_edges,
            )
        )
        violations.extend(
            _check_structural_smells(
                rel_posix=rel_posix,
                rel_parts=rel_parts,
                line_count=len(text.splitlines()),
                tree=tree,
                max_lines=max_lines,
                max_init_params=max_init_params,
                max_branches=max_branches,
            )
        )

    for cycle in _find_module_cycles(module_edges):
        violations.append(
            Violation(
                "error",
                "NO_MODULE_CYCLES",
                "modules/" + cycle[0],
                1,
                f"Circular dependency detected across modules: {' -> '.join(cycle)}",
            )
        )
    return violations


def format_violation(
    v: Violation, *, github_actions: bool = False, prefix: str = "backend/app/"
) -> str:
    """Format a violation cleanly for terminals or GitHub Actions PR annotations."""
    if github_actions:
        cmd = "::error" if v.severity == "error" else "::warning"
        return f"{cmd} file={prefix}{v.file},line={v.line},title={v.rule}::{v.message}"
    tag = "[ARCH ERROR]" if v.severity == "error" else "[ARCH WARN] "
    return f"{tag} {v.file}:{v.line} [{v.rule}] {v.message}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check Hexagonal Architecture & SOLID boundaries.")
    parser.add_argument(
        "--strict-warnings", action="store_true", help="Exit non-zero on warnings too."
    )
    args = parser.parse_args(argv)

    script_dir = Path(__file__).resolve().parent
    app_root = script_dir.parent / "app"
    baseline = script_dir / "arch_baseline.json"
    gh_actions = os.getenv("GITHUB_ACTIONS", "").lower() == "true"

    violations = analyze_architecture(app_root, baseline_path=baseline)
    errors = [v for v in violations if v.severity == "error"]
    warnings = [v for v in violations if v.severity == "warning"]

    for v in violations:
        print(format_violation(v, github_actions=gh_actions))

    print(f"\nArchitecture summary: {len(errors)} error(s), {len(warnings)} warning(s).")
    if errors or (args.strict_warnings and warnings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
