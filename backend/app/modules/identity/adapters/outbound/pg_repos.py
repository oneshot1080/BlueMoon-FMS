import uuid
from datetime import datetime

from sqlalchemy import select, update

from app.modules.identity.adapters.outbound.models import PhienDangNhapORM, TaiKhoanORM
from app.modules.identity.application.ports import SessionRepositoryPort, UserRepositoryPort
from app.modules.identity.domain.entities import AuthSession, UserAccount
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork


def _to_user(row: TaiKhoanORM) -> UserAccount:
    return UserAccount(
        id=row.id,
        email=row.email,
        hashed_password=row.hashed_password,
        ho_ten=row.ho_ten,
        vai_tro=row.vai_tro,
        is_active=row.is_active,
        failed_attempts=row.failed_attempts,
        locked_until=row.locked_until,
    )


def _to_session(row: PhienDangNhapORM) -> AuthSession:
    return AuthSession(
        id=row.id,
        tai_khoan_id=row.tai_khoan_id,
        jti=row.jti,
        last_activity_at=row.last_activity_at,
        expires_at=row.expires_at,
        revoked_at=row.revoked_at,
        ip_address=str(row.ip_address) if row.ip_address is not None else None,
    )


class PostgresUserRepository(UserRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_email(self, email: str) -> UserAccount | None:
        row = self._uow.active_session.scalar(
            select(TaiKhoanORM).where(TaiKhoanORM.email == email)
        )
        return _to_user(row) if row is not None else None

    def get_by_id(self, user_id: uuid.UUID) -> UserAccount | None:
        row = self._uow.active_session.scalar(select(TaiKhoanORM).where(TaiKhoanORM.id == user_id))
        return _to_user(row) if row is not None else None

    def list_all(self) -> list[UserAccount]:
        rows = self._uow.active_session.scalars(select(TaiKhoanORM).order_by(TaiKhoanORM.email))
        return [_to_user(row) for row in rows]

    def add(self, user: UserAccount) -> None:
        self._uow.active_session.add(
            TaiKhoanORM(
                id=user.id,
                email=user.email,
                hashed_password=user.hashed_password,
                ho_ten=user.ho_ten,
                vai_tro=user.vai_tro,
                is_active=user.is_active,
                failed_attempts=user.failed_attempts,
                locked_until=user.locked_until,
            )
        )

    def save(self, user: UserAccount) -> None:
        row = self._uow.active_session.scalar(select(TaiKhoanORM).where(TaiKhoanORM.id == user.id))
        if row is None:
            return
        row.email = user.email
        row.hashed_password = user.hashed_password
        row.ho_ten = user.ho_ten
        row.vai_tro = user.vai_tro
        row.is_active = user.is_active
        row.failed_attempts = user.failed_attempts
        row.locked_until = user.locked_until


class PostgresSessionRepository(SessionRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_jti(self, jti: uuid.UUID) -> AuthSession | None:
        row = self._uow.active_session.scalar(
            select(PhienDangNhapORM).where(PhienDangNhapORM.jti == jti)
        )
        return _to_session(row) if row is not None else None

    def add(self, session_row: AuthSession) -> None:
        self._uow.active_session.add(
            PhienDangNhapORM(
                id=session_row.id,
                tai_khoan_id=session_row.tai_khoan_id,
                jti=session_row.jti,
                last_activity_at=session_row.last_activity_at,
                expires_at=session_row.expires_at,
                revoked_at=session_row.revoked_at,
                ip_address=session_row.ip_address,
            )
        )

    def mark_revoked(self, jti: uuid.UUID, revoked_at: datetime) -> None:
        self._uow.active_session.execute(
            update(PhienDangNhapORM)
            .where(PhienDangNhapORM.jti == jti, PhienDangNhapORM.revoked_at.is_(None))
            .values(revoked_at=revoked_at)
        )

    def touch_activity(self, jti: uuid.UUID, last_activity_at: datetime) -> None:
        self._uow.active_session.execute(
            update(PhienDangNhapORM)
            .where(PhienDangNhapORM.jti == jti)
            .values(last_activity_at=last_activity_at)
        )

    def revoke_all_for_user(self, user_id: uuid.UUID, revoked_at: datetime) -> None:
        self._uow.active_session.execute(
            update(PhienDangNhapORM)
            .where(
                PhienDangNhapORM.tai_khoan_id == user_id,
                PhienDangNhapORM.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
