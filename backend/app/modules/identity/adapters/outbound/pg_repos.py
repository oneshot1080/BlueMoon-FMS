import uuid
from datetime import datetime

from sqlalchemy import select, update

from app.modules.identity.adapters.outbound.models import PhienDangNhapORM, TaiKhoanORM
from app.modules.identity.application.ports import SessionRepositoryPort, UserRepositoryPort
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork


class PostgresUserRepository(UserRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_email(self, email: str) -> TaiKhoanORM | None:
        return self._uow.active_session.scalar(
            select(TaiKhoanORM).where(TaiKhoanORM.email == email)
        )

    def get_by_id(self, user_id: uuid.UUID) -> TaiKhoanORM | None:
        return self._uow.active_session.scalar(select(TaiKhoanORM).where(TaiKhoanORM.id == user_id))

    def list_all(self) -> list[TaiKhoanORM]:
        return list(
            self._uow.active_session.scalars(select(TaiKhoanORM).order_by(TaiKhoanORM.email))
        )

    def add(self, user: TaiKhoanORM) -> None:
        self._uow.active_session.add(user)


class PostgresSessionRepository(SessionRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_jti(self, jti: uuid.UUID) -> PhienDangNhapORM | None:
        return self._uow.active_session.scalar(
            select(PhienDangNhapORM).where(PhienDangNhapORM.jti == jti)
        )

    def add(self, session_row: PhienDangNhapORM) -> None:
        self._uow.active_session.add(session_row)

    def revoke_all_for_user(self, user_id: uuid.UUID, revoked_at: datetime) -> None:
        self._uow.active_session.execute(
            update(PhienDangNhapORM)
            .where(
                PhienDangNhapORM.tai_khoan_id == user_id,
                PhienDangNhapORM.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
