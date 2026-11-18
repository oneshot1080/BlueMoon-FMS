import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass
class UserAccount:
    id: uuid.UUID
    email: str
    hashed_password: str
    ho_ten: str
    vai_tro: str
    is_active: bool = True
    failed_attempts: int = 0
    locked_until: datetime | None = None


@dataclass
class AuthSession:
    id: uuid.UUID
    tai_khoan_id: uuid.UUID
    jti: uuid.UUID
    last_activity_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    ip_address: str | None = None
