from types import TracebackType

from sqlalchemy.orm import Session, sessionmaker

from app.shared.application.ports import UnitOfWorkPort


class SQLAlchemyUnitOfWork(UnitOfWorkPort):
    """Concrete UnitOfWork managing a single ACID PostgreSQL transaction."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self.session: Session | None = None

    @property
    def active_session(self) -> Session:
        if self.session is None:
            raise RuntimeError("UnitOfWork chưa được mở trong khối 'with uow:'.")
        return self.session

    def __enter__(self) -> "SQLAlchemyUnitOfWork":
        self.session = self._session_factory()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self.session is None:
            return
        try:
            if exc_type is not None:
                self.session.rollback()
        finally:
            self.session.close()
            self.session = None

    def commit(self) -> None:
        if self.session is not None:
            self.session.commit()

    def rollback(self) -> None:
        if self.session is not None:
            self.session.rollback()
