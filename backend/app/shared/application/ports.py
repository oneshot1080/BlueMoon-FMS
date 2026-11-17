from abc import ABC, abstractmethod
from types import TracebackType
from typing import Any


class UnitOfWorkPort(ABC):
    """Transaction boundary port ensuring atomic DB + Audit Log commits."""

    @abstractmethod
    def __enter__(self) -> "UnitOfWorkPort": ...

    @abstractmethod
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...

    @abstractmethod
    def commit(self) -> None: ...

    @abstractmethod
    def rollback(self) -> None: ...


class SecretProviderPort(ABC):
    """Abstract provider for reading sensitive keys (Docker Secrets / KMS)."""

    @abstractmethod
    def get_secret(self, name: str) -> str: ...


class CccdCryptoPort(ABC):
    """Encrypt/decrypt sensitive CCCD numbers and generate HMAC blind indexes."""

    @abstractmethod
    def encrypt(self, raw_cccd: str) -> tuple[str, str, str]:
        """Return (ciphertext_v1, hmac_hex_64, last4)."""
        ...

    @abstractmethod
    def decrypt(self, ciphertext: str) -> str: ...

    @abstractmethod
    def compute_hmac(self, raw_cccd: str) -> str: ...


class AuditPort(ABC):
    """Append-only audit log port writing sanitized events to NHAT_KY_TRUY_CAP."""

    @abstractmethod
    def record(
        self,
        *,
        tai_khoan_id: Any,
        hanh_dong: str,
        doi_tuong: str,
        du_lieu_thay_doi: dict[str, Any] | None = None,
        dia_chi_ip: str | None = None,
    ) -> None: ...


class MailPort(ABC):
    """Outbound email delivery port."""

    @abstractmethod
    async def send_email(self, *, to_email: str, subject: str, html_body: str) -> None: ...


class ExportPort(ABC):
    """Outbound Excel (.xlsx) and PDF (.pdf) report generation port."""

    @abstractmethod
    def export_excel(self, *, title: str, headers: list[str], rows: list[list[Any]]) -> bytes: ...

    @abstractmethod
    def export_pdf(self, *, title: str, headers: list[str], rows: list[list[Any]]) -> bytes: ...
