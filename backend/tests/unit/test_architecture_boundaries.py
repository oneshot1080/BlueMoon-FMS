"""Automated AST & policy checks enforcing Modular Hexagonal Architecture & SOLID boundaries."""

from pathlib import Path

from scripts.check_architecture import analyze_architecture, format_violation

BACKEND_ROOT = Path(__file__).resolve().parents[2]
APP_ROOT = BACKEND_ROOT / "app"
BASELINE_PATH = BACKEND_ROOT / "scripts" / "arch_baseline.json"


def test_real_codebase_has_zero_architecture_errors() -> None:
    """Real codebase must have 0 blocking hexagonal boundary or cycle errors."""
    violations = analyze_architecture(APP_ROOT, baseline_path=BASELINE_PATH)
    errors = [v for v in violations if v.severity == "error"]
    assert not errors, "\n".join(format_violation(e) for e in errors)


def test_ports_cannot_import_adapters_or_frameworks(tmp_path: Path) -> None:
    """Ports live in application/ and may only depend on domain/stdlib, never adapters."""
    mod_dir = tmp_path / "modules" / "demo" / "application"
    mod_dir.mkdir(parents=True)
    (mod_dir / "ports.py").write_text(
        "from app.modules.demo.adapters.outbound.pg_repos import DemoRepo\n",
        encoding="utf-8",
    )
    violations = analyze_architecture(tmp_path)
    rules = {(v.severity, v.rule) for v in violations}
    assert ("error", "PORT_INWARD_ONLY") in rules


def test_domain_and_application_reject_orm_and_frameworks(tmp_path: Path) -> None:
    """domain/ stays pure Python; application/ cannot import ORM models or FastAPI."""
    domain_dir = tmp_path / "modules" / "demo" / "domain"
    app_dir = tmp_path / "modules" / "demo" / "application"
    domain_dir.mkdir(parents=True)
    app_dir.mkdir(parents=True)

    (domain_dir / "rules.py").write_text("import sqlalchemy\n", encoding="utf-8")
    (app_dir / "service.py").write_text(
        "from fastapi import APIRouter\n"
        "from app.modules.demo.adapters.outbound.models import DemoORM\n",
        encoding="utf-8",
    )
    violations = analyze_architecture(tmp_path)
    rules = {(v.severity, v.rule) for v in violations}
    assert ("error", "DOMAIN_PURE") in rules
    assert ("error", "APP_ORM_FREE") in rules


def test_cross_module_outbound_warns_if_baselined_and_fails_if_new(tmp_path: Path) -> None:
    """Known outbound SQL coupling emits a warning; unregistered new coupling is an error."""
    billing_out = tmp_path / "modules" / "billing" / "adapters" / "outbound"
    other_out = tmp_path / "modules" / "other" / "adapters" / "outbound"
    billing_out.mkdir(parents=True)
    other_out.mkdir(parents=True)

    (billing_out / "pg_repos.py").write_text(
        "from app.modules.residence.adapters.outbound.models import CanHoORM\n",
        encoding="utf-8",
    )
    (other_out / "pg_repos.py").write_text(
        "from app.modules.residence.adapters.outbound.models import CanHoORM\n",
        encoding="utf-8",
    )

    baseline = tmp_path / "arch_baseline.json"
    baseline.write_text(
        '{"allowed_cross_module_outbound": ["modules/billing/adapters/outbound/pg_repos.py"]}',
        encoding="utf-8",
    )

    violations = analyze_architecture(tmp_path, baseline_path=baseline)
    by_file = {(v.file, v.severity, v.rule): v for v in violations}
    known_key = (
        "modules/billing/adapters/outbound/pg_repos.py",
        "warning",
        "CROSS_MODULE_OUTBOUND",
    )
    new_key = (
        "modules/other/adapters/outbound/pg_repos.py",
        "error",
        "CROSS_MODULE_OUTBOUND",
    )
    assert known_key in by_file
    assert new_key in by_file

    gha_warn = format_violation(by_file[known_key], github_actions=True)
    assert gha_warn.startswith(
        "::warning file=backend/app/modules/billing/adapters/outbound/pg_repos.py,"
    )


def test_module_cycles_fail_hard_and_size_smells_warn(tmp_path: Path) -> None:
    """Module cycles fail hard; oversized files emit soft warnings without failing."""
    a_out = tmp_path / "modules" / "alpha" / "adapters" / "outbound"
    b_out = tmp_path / "modules" / "beta" / "adapters" / "outbound"
    a_out.mkdir(parents=True)
    b_out.mkdir(parents=True)

    (a_out / "x.py").write_text(
        "from app.modules.beta.adapters.outbound.y import Y\n" + ("# pad\n" * 405),
        encoding="utf-8",
    )
    (b_out / "y.py").write_text(
        "from app.modules.alpha.adapters.outbound.x import X\n",
        encoding="utf-8",
    )

    violations = analyze_architecture(tmp_path)
    rules = {(v.severity, v.rule) for v in violations}
    assert ("error", "NO_MODULE_CYCLES") in rules
    assert ("warning", "FILE_SIZE_BUDGET") in rules
