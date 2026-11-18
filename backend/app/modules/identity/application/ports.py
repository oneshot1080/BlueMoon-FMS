import uuid
from abc import ABC, abstractmethod
from datetime import datetime

from app.modules.identity.domain.entities import AuthSession, UserAccount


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
    def get_by_email(self, email: str) -> UserAccount | None: ...

    @abstractmethod
    def get_by_id(self, user_id: uuid.UUID) -> UserAccount | None: ...

    @abstractmethod
    def list_all(self) -> list[UserAccount]: ...

    @abstractmethod
    def add(self, user: UserAccount) -> None: ...

    @abstractmethod
    def save(self, user: UserAccount) -> None: ...


class SessionRepositoryPort(ABC):
    @abstractmethod
    def get_by_jti(self, jti: uuid.UUID) -> AuthSession | None: ...

    @abstractmethod
    def add(self, session_row: AuthSession) -> None: ...

    @abstractmethod
    def mark_revoked(self, jti: uuid.UUID, revoked_at: datetime) -> None: ...

    @abstractmethod
    def touch_activity(self, jti: uuid.UUID, last_activity_at: datetime) -> None: ...

    @abstractmethod
    def revoke_all_for_user(self, user_id: uuid.UUID, revoked_at: datetime) -> None: ...
