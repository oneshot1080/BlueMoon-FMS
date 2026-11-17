from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Shared SQLAlchemy 2 declarative base across all modules."""


def create_db_engine(database_url: str) -> Engine:
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    if database_url.startswith("sqlite"):
        return create_engine(database_url, connect_args=connect_args)
    return create_engine(database_url, pool_pre_ping=True, pool_size=10, max_overflow=10)


def create_db_session_factory(
    database_url: str | None = None, *, engine: Engine | None = None
) -> sessionmaker[Session]:
    target_engine = engine or create_db_engine(database_url or "")
    return sessionmaker(
        bind=target_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
