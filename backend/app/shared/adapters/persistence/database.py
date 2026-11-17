from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Shared SQLAlchemy 2 declarative base across all modules."""


def create_db_session_factory(database_url: str) -> sessionmaker[Session]:
    engine = create_engine(database_url, pool_pre_ping=True, pool_size=10, max_overflow=10)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
