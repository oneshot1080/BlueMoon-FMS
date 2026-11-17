import uuid

from argon2 import PasswordHasher
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.settings import Settings
from app.modules.identity.adapters.outbound.models import CasbinRuleORM, TaiKhoanORM
from app.shared.adapters.persistence.database import create_db_session_factory
from app.shared.adapters.secrets.docker_secret import DockerSecretProvider

DEFAULT_CASBIN_POLICIES: list[tuple[str, str, str]] = [
    # ADMIN
    ("ADMIN", "/api/v1/admin/*", "GET"),
    ("ADMIN", "/api/v1/admin/*", "POST"),
    ("ADMIN", "/api/v1/admin/*", "PATCH"),
    ("ADMIN", "/api/v1/admin/*", "DELETE"),
    # TO_TRUONG
    ("TO_TRUONG", "/api/v1/can-ho", "GET"),
    ("TO_TRUONG", "/api/v1/can-ho", "POST"),
    ("TO_TRUONG", "/api/v1/can-ho/*", "GET"),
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
    ("KE_TOAN", "/api/v1/phuong-tien/*", "POST"),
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


def seed_session(session: Session) -> None:
    ph = PasswordHasher()
    admin_email = "admin@bluemoon-fms.local"
    admin = session.scalar(select(TaiKhoanORM).where(TaiKhoanORM.email == admin_email))
    if admin is None:
        admin = TaiKhoanORM(
            id=uuid.uuid4(),
            email=admin_email,
            hashed_password=ph.hash("BlueMoon@Admin2026!"),
            ho_ten="Quản trị viên Hệ thống",
            vai_tro="ADMIN",
            is_active=True,
        )
        session.add(admin)
        session.flush()
        session.add(CasbinRuleORM(ptype="g", v0=str(admin.id), v1="ADMIN"))

    existing_p = {
        (r.v0, r.v1, r.v2)
        for r in session.scalars(select(CasbinRuleORM).where(CasbinRuleORM.ptype == "p"))
    }
    for sub, obj, act in DEFAULT_CASBIN_POLICIES:
        if (sub, obj, act) not in existing_p:
            session.add(CasbinRuleORM(ptype="p", v0=sub, v1=obj, v2=act))

    session.commit()


def run_seed() -> None:
    settings = Settings()
    secrets = DockerSecretProvider(settings.secrets_dir)
    db_url = settings.build_database_url(secrets.get_secret("db_password"))
    session_factory = create_db_session_factory(db_url)
    with session_factory() as session:
        seed_session(session)


if __name__ == "__main__":
    run_seed()
