import uuid

from argon2 import PasswordHasher
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config.settings import Settings
from app.modules.identity.adapters.outbound.models import CasbinRuleORM, TaiKhoanORM
from app.shared.adapters.persistence.database import create_db_session_factory
from app.shared.adapters.persistence.system_settings import seed_default_system_settings
from app.shared.adapters.secrets.docker_secret import DockerSecretProvider

DEFAULT_CASBIN_POLICIES: list[tuple[str, str, str]] = [
    # ADMIN (explicit endpoint routes — least privilege)
    ("ADMIN", "/api/v1/admin/users", "GET"),
    ("ADMIN", "/api/v1/admin/users", "POST"),
    ("ADMIN", "/api/v1/admin/users/*", "PATCH"),
    ("ADMIN", "/api/v1/admin/casbin-policies", "GET"),
    ("ADMIN", "/api/v1/admin/casbin-policies", "POST"),
    ("ADMIN", "/api/v1/admin/casbin-policies", "DELETE"),
    ("ADMIN", "/api/v1/admin/settings", "GET"),
    ("ADMIN", "/api/v1/admin/settings", "PATCH"),
    ("ADMIN", "/api/v1/admin/audit-logs", "GET"),
    # TO_TRUONG
    ("TO_TRUONG", "/api/v1/can-ho", "GET"),
    ("TO_TRUONG", "/api/v1/can-ho", "POST"),
    ("TO_TRUONG", "/api/v1/ho-khau", "GET"),
    ("TO_TRUONG", "/api/v1/ho-khau", "POST"),
    ("TO_TRUONG", "/api/v1/ho-khau/*", "GET"),
    ("TO_TRUONG", "/api/v1/ho-khau/*", "POST"),
    ("TO_TRUONG", "/api/v1/ho-khau/*", "PATCH"),
    ("TO_TRUONG", "/api/v1/nhan-khau", "GET"),
    ("TO_TRUONG", "/api/v1/nhan-khau", "POST"),
    ("TO_TRUONG", "/api/v1/nhan-khau/*", "GET"),
    ("TO_TRUONG", "/api/v1/nhan-khau/*", "POST"),
    ("TO_TRUONG", "/api/v1/nhan-khau/*", "PATCH"),
    ("TO_TRUONG", "/api/v1/tam-tru-vang", "GET"),
    ("TO_TRUONG", "/api/v1/tam-tru-vang", "POST"),
    ("TO_TRUONG", "/api/v1/tam-tru-vang/*", "GET"),
    ("TO_TRUONG", "/api/v1/tam-tru-vang/*", "PATCH"),
    ("TO_TRUONG", "/api/v1/thong-ke/dan-cu", "GET"),
    ("TO_TRUONG", "/api/v1/bao-cao/dan-cu.xlsx", "GET"),
    # KE_TOAN
    ("KE_TOAN", "/api/v1/can-ho", "GET"),
    ("KE_TOAN", "/api/v1/ho-khau", "GET"),
    ("KE_TOAN", "/api/v1/ho-khau/*", "GET"),
    ("KE_TOAN", "/api/v1/khoan-thu", "GET"),
    ("KE_TOAN", "/api/v1/khoan-thu", "POST"),
    ("KE_TOAN", "/api/v1/khoan-thu/*", "PATCH"),
    ("KE_TOAN", "/api/v1/dot-thu", "GET"),
    ("KE_TOAN", "/api/v1/dot-thu", "POST"),
    ("KE_TOAN", "/api/v1/dot-thu/*", "GET"),
    ("KE_TOAN", "/api/v1/dot-thu/*", "POST"),
    ("KE_TOAN", "/api/v1/chi-so", "GET"),
    ("KE_TOAN", "/api/v1/chi-so", "POST"),
    ("KE_TOAN", "/api/v1/chi-so/*", "GET"),
    ("KE_TOAN", "/api/v1/chi-so/*", "POST"),
    ("KE_TOAN", "/api/v1/phuong-tien", "GET"),
    ("KE_TOAN", "/api/v1/phuong-tien", "POST"),
    ("KE_TOAN", "/api/v1/phuong-tien/import", "POST"),
    ("KE_TOAN", "/api/v1/phuong-tien/*", "PATCH"),
    ("KE_TOAN", "/api/v1/cong-no/*", "GET"),
    ("KE_TOAN", "/api/v1/phieu-thu", "GET"),
    ("KE_TOAN", "/api/v1/phieu-thu", "POST"),
    ("KE_TOAN", "/api/v1/phieu-thu/*", "GET"),
    ("KE_TOAN", "/api/v1/phieu-thu/*", "POST"),
    ("KE_TOAN", "/api/v1/thong-ke/thu-phi", "GET"),
    ("KE_TOAN", "/api/v1/bao-cao/thu-phi.xlsx", "GET"),
    ("KE_TOAN", "/api/v1/bao-cao/thu-phi.pdf", "GET"),
]

DEPRECATED_CASBIN_POLICIES: tuple[tuple[str, str, str], ...] = (
    ("ADMIN", "/api/v1/admin/*", "GET"),
    ("ADMIN", "/api/v1/admin/*", "POST"),
    ("ADMIN", "/api/v1/admin/*", "PATCH"),
    ("ADMIN", "/api/v1/admin/*", "DELETE"),
    ("TO_TRUONG", "/api/v1/can-ho/*", "GET"),
    ("KE_TOAN", "/api/v1/phuong-tien/*", "POST"),
)


def _resolve_initial_admin_password(
    cfg: Settings, secrets: DockerSecretProvider | None = None
) -> str:
    if cfg.initial_admin_password:
        return cfg.initial_admin_password
    if secrets is not None:
        try:
            return secrets.get_secret("initial_admin_password")
        except RuntimeError:
            pass
    if cfg.app_env.lower() == "production":
        raise RuntimeError(
            "Production requires INITIAL_ADMIN_PASSWORD or /run/secrets/initial_admin_password."
        )
    return "BlueMoon@Admin2026!"


def seed_session(
    session: Session,
    *,
    cfg: Settings | None = None,
    initial_admin_password: str | None = None,
) -> None:
    resolved_cfg = cfg or Settings()
    ph = PasswordHasher()
    admin_email = resolved_cfg.initial_admin_email.strip().lower()
    admin = session.scalar(select(TaiKhoanORM).where(TaiKhoanORM.email == admin_email))
    if admin is None:
        raw_password = initial_admin_password or _resolve_initial_admin_password(resolved_cfg)
        admin = TaiKhoanORM(
            id=uuid.uuid4(),
            email=admin_email,
            hashed_password=ph.hash(raw_password),
            ho_ten="Quản trị viên Hệ thống",
            vai_tro="ADMIN",
            is_active=True,
        )
        session.add(admin)
        session.flush()
        session.add(CasbinRuleORM(ptype="g", v0=str(admin.id), v1="ADMIN"))

    for sub, obj, act in DEPRECATED_CASBIN_POLICIES:
        session.execute(
            delete(CasbinRuleORM).where(
                CasbinRuleORM.ptype == "p",
                CasbinRuleORM.v0 == sub,
                CasbinRuleORM.v1 == obj,
                CasbinRuleORM.v2 == act,
            )
        )

    existing_p = {
        (r.v0, r.v1, r.v2)
        for r in session.scalars(select(CasbinRuleORM).where(CasbinRuleORM.ptype == "p"))
    }
    for sub, obj, act in DEFAULT_CASBIN_POLICIES:
        if (sub, obj, act) not in existing_p:
            session.add(CasbinRuleORM(ptype="p", v0=sub, v1=obj, v2=act))

    seed_default_system_settings(session, resolved_cfg)
    session.commit()


def run_seed() -> None:
    settings = Settings()
    secrets = DockerSecretProvider(settings.secrets_dir)
    db_url = settings.build_database_url(secrets.get_secret("db_password"))
    init_pw = _resolve_initial_admin_password(settings, secrets)
    session_factory = create_db_session_factory(db_url)
    with session_factory() as session:
        seed_session(session, cfg=settings, initial_admin_password=init_pw)


if __name__ == "__main__":
    run_seed()
