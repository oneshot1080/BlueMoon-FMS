import base64
import hashlib
import hmac
import os
import re

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.shared.application.ports import CccdCryptoPort
from app.shared.domain.exceptions import ValidationError

_CCCD_VALID_RE = re.compile(r"^\d{12}$")


def _decode_key_32(b64_key: str) -> bytes:
    raw = base64.urlsafe_b64decode(b64_key.encode("utf-8"))
    if len(raw) != 32:
        raise ValueError("Khóa mã hóa/HMAC phải có độ dài chính xác 32 bytes.")
    return raw


class AesHmacCccdCrypto(CccdCryptoPort):
    """AES-256-GCM column encryption with key versioning (v1:) + HMAC-SHA256 blind index."""

    KEY_VERSION = "v1"

    def __init__(self, *, enc_key_b64: str, hmac_key_b64: str) -> None:
        self._enc_key = _decode_key_32(enc_key_b64)
        self._hmac_key = _decode_key_32(hmac_key_b64)
        self._aesgcm = AESGCM(self._enc_key)

    def _validate_cccd(self, raw_cccd: str) -> str:
        cleaned = raw_cccd.strip()
        if not _CCCD_VALID_RE.match(cleaned):
            raise ValidationError("Số CCCD phải gồm đúng 12 chữ số.")
        return cleaned

    def compute_hmac(self, raw_cccd: str) -> str:
        cleaned = self._validate_cccd(raw_cccd)
        return hmac.new(self._hmac_key, cleaned.encode("utf-8"), hashlib.sha256).hexdigest()

    def encrypt(self, raw_cccd: str) -> tuple[str, str, str]:
        cleaned = self._validate_cccd(raw_cccd)
        nonce = os.urandom(12)
        ct = self._aesgcm.encrypt(nonce, cleaned.encode("utf-8"), None)
        payload = base64.urlsafe_b64encode(nonce + ct).decode("utf-8")
        return f"{self.KEY_VERSION}:{payload}", self.compute_hmac(cleaned), cleaned[-4:]

    def decrypt(self, ciphertext: str) -> str:
        if not ciphertext or ":" not in ciphertext:
            raise ValueError("Định dạng bản mã CCCD không hợp lệ.")
        version, payload = ciphertext.split(":", 1)
        if version != self.KEY_VERSION:
            raise ValueError(f"Không hỗ trợ phiên bản khóa '{version}'.")
        blob = base64.urlsafe_b64decode(payload.encode("utf-8"))
        nonce, ct = blob[:12], blob[12:]
        return self._aesgcm.decrypt(nonce, ct, None).decode("utf-8")
