import uuid
from datetime import UTC, datetime

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.modules.identity.application.ports import PasswordHasherPort, TokenServicePort
from app.shared.domain.exceptions import UnauthorizedError


class Argon2PasswordHasher(PasswordHasherPort):
    def __init__(self) -> None:
        self._ph = PasswordHasher()

    def hash(self, raw_password: str) -> str:
        return self._ph.hash(raw_password)

    def verify(self, raw_password: str, hashed_password: str) -> bool:
        try:
            return self._ph.verify(hashed_password, raw_password)
        except VerifyMismatchError:
            return False


class PyJwtTokenService(TokenServicePort):
    def __init__(self, secret: str, algorithm: str = "HS256") -> None:
        self._secret = secret
        self._algorithm = algorithm

    def create_access_token(
        self, *, user_id: uuid.UUID, jti: uuid.UUID, expires_at: datetime
    ) -> str:
        payload = {
            "sub": str(user_id),
            "jti": str(jti),
            "iat": int(datetime.now(UTC).timestamp()),
            "exp": int(expires_at.timestamp()),
        }
        return jwt.encode(payload, self._secret, algorithm=self._algorithm)

    def decode_access_token(self, token: str) -> tuple[uuid.UUID, uuid.UUID]:
        try:
            payload = jwt.decode(token, self._secret, algorithms=[self._algorithm])
            return uuid.UUID(payload["sub"]), uuid.UUID(payload["jti"])
        except Exception as exc:
            raise UnauthorizedError("Token xác thực không hợp lệ hoặc đã hết hạn.") from exc
