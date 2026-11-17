from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.config.settings import Settings
from app.shared.adapters.persistence.database import Base
from app.shared.adapters.secrets.docker_secret import DockerSecretProvider

# Import all ORM models so Alembic autogenerate detects all 19 tables
from app.modules.audit.adapters.outbound.models import NhatKyTruyCapORM  # noqa: F401
from app.modules.billing.adapters.outbound.models import (  # noqa: F401
    BangGiaBacThangORM,
    ChiSoDichVuORM,
    ChiTietPhieuThuORM,
    CongNoHoKhauORM,
    DotThuKhoanThuORM,
    DotThuORM,
    KhoanThuORM,
    PhieuThuORM,
)
from app.modules.identity.adapters.outbound.models import (  # noqa: F401
    CasbinRuleORM,
    PhienDangNhapORM,
    TaiKhoanORM,
)
from app.modules.reporting.adapters.outbound.models import LichSuNhacNoORM  # noqa: F401
from app.modules.residence.adapters.outbound.models import (  # noqa: F401
    CanHoORM,
    HoKhauORM,
    LichSuHoKhauORM,
    NhanKhauORM,
    PhuongTienORM,
    TamTruTamVangORM,
)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _get_database_url() -> str:
    configured = config.get_main_option("sqlalchemy.url")
    if configured:
        return configured
    settings = Settings()
    secrets = DockerSecretProvider(settings.secrets_dir)
    return settings.build_database_url(secrets.get_secret("db_password"))


def run_migrations_offline() -> None:
    context.configure(
        url=_get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = _get_database_url()
    connectable = engine_from_config(
        configuration, prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
