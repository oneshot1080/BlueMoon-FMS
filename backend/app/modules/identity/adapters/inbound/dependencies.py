import ipaddress
import uuid
from dataclasses import dataclass

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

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
    user, jti = container.build_identity_use_cases().authenticate_token(creds.credentials)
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
