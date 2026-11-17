import ipaddress
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.modules.identity.adapters.outbound.models import TaiKhoanORM
from app.modules.identity.adapters.outbound.pg_repos import (
    PostgresSessionRepository,
    PostgresUserRepository,
)
from app.modules.identity.domain.session_policy import is_session_valid, should_touch_activity
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork
from app.shared.domain.exceptions import ForbiddenError, UnauthorizedError

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedUser:
    id: uuid.UUID
    email: str
    ho_ten: str
    vai_tro: str
    jti: uuid.UUID


def get_container(request: Request):
    container = getattr(request.app.state, "container", None)
    if container is None:
        from app.bootstrap import build_container

        container = build_container()
        request.app.state.container = container
    return container


def get_uow(request: Request) -> SQLAlchemyUnitOfWork:
    container = get_container(request)
    return SQLAlchemyUnitOfWork(container.session_factory)


def get_client_ip(request: Request) -> str | None:
    # Prefer X-Real-IP set authoritatively by Nginx over spoofable left-most XFF hops.
    real_ip = request.headers.get("X-Real-IP")
    xff = request.headers.get("X-Forwarded-For")
    fallback = request.client.host if request.client else None
    candidate = (
        real_ip.strip()
        if real_ip and real_ip.strip()
        else (xff.split(",")[-1].strip() if xff else fallback)
    )
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> AuthenticatedUser:
    if creds is None or not creds.credentials:
        raise UnauthorizedError("Thiếu token xác thực.")
    container = get_container(request)
    user_id, jti = container.token_service.decode_access_token(creds.credentials)

    uow = SQLAlchemyUnitOfWork(container.session_factory)
    now = datetime.now(UTC)
    with uow:
        sessions = PostgresSessionRepository(uow)
        users = PostgresUserRepository(uow)
        session_row = sessions.get_by_jti(jti)
        if session_row is None or session_row.tai_khoan_id != user_id:
            raise UnauthorizedError("Phiên đăng nhập không tồn tại hoặc đã hết hạn.")

        last_act = session_row.last_activity_at
        exp_at = session_row.expires_at
        rev_at = session_row.revoked_at
        if last_act.tzinfo is None:
            last_act = last_act.replace(tzinfo=UTC)
        if exp_at.tzinfo is None:
            exp_at = exp_at.replace(tzinfo=UTC)
        if rev_at is not None and rev_at.tzinfo is None:
            rev_at = rev_at.replace(tzinfo=UTC)

        if not is_session_valid(
            last_activity_at=last_act,
            expires_at=exp_at,
            revoked_at=rev_at,
            idle_timeout_minutes=container.settings.session_idle_timeout_minutes,
            now=now,
        ):
            raise UnauthorizedError("Phiên làm việc đã hết hạn do không thao tác hoặc bị thu hồi.")

        user: TaiKhoanORM | None = users.get_by_id(user_id)
        if user is None or not user.is_active:
            raise ForbiddenError("Tài khoản đã bị khóa hoặc không tồn tại.")

        if should_touch_activity(last_activity_at=last_act, now=now):
            session_row.last_activity_at = now
            uow.commit()

        return AuthenticatedUser(
            id=user.id,
            email=user.email,
            ho_ten=user.ho_ten,
            vai_tro=user.vai_tro,
            jti=jti,
        )


def require_permission(
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    container = get_container(request)
    allowed = container.policy_engine.enforce(
        user_id=str(current_user.id),
        obj=request.url.path,
        act=request.method.upper(),
    )
    if not allowed:
        raise ForbiddenError("Bạn không có quyền truy cập chức năng này theo chính sách PyCasbin.")
    return current_user
