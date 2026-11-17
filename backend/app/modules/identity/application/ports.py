import uuid
from abc import ABC, abstractmethod
from datetime import datetime

from app.modules.identity.adapters.outbound.models import PhienDangNhapORM, TaiKhoanORM


class PasswordHasherPort(ABC):
    @abstractmethod
    def hash(self, raw_password: str) -> str: ...

    @abstractmethod
    def verify(self, raw_password: str, hashed_password: str) -> bool: ...


class TokenServicePort(ABC):
    @abstractmethod
    def create_access_token(
        self, *, user_id: uuid.UUID, jti: uuid.UUID, expires_at: datetime
    ) -> str: ...

    @abstractmethod
    def decode_access_token(self, token: str) -> tuple[uuid.UUID, uuid.UUID]: ...


class PolicyEnginePort(ABC):
    @abstractmethod
    def enforce(self, *, user_id: str, obj: str, act: str) -> bool: ...

    @abstractmethod
    def sync_user_role(self, *, user_id: str, role: str) -> None: ...

    @abstractmethod
    def list_policies(self) -> list[tuple[str, str, str]]: ...

    @abstractmethod
    def add_policy(self, *, sub: str, obj: str, act: str) -> bool: ...

    @abstractmethod
    def remove_policy(self, *, sub: str, obj: str, act: str) -> bool: ...


class UserRepositoryPort(ABC):
    @abstractmethod
    def get_by_email(self, email: str) -> TaiKhoanORM | None: ...

    @abstractmethod
    def get_by_id(self, user_id: uuid.UUID) -> TaiKhoanORM | None: ...

    @abstractmethod
    def list_all(self) -> list[TaiKhoanORM]: ...

    @abstractmethod
    def add(self, user: TaiKhoanORM) -> None: ...


class SessionRepositoryPort(ABC):
    @abstractmethod
    def get_by_jti(self, jti: uuid.UUID) -> PhienDangNhapORM | None: ...

    @abstractmethod
    def add(self, session_row: PhienDangNhapORM) -> None: ...

    @abstractmethod
    def revoke_all_for_user(self, user_id: uuid.UUID, revoked_at: datetime) -> None: ...
