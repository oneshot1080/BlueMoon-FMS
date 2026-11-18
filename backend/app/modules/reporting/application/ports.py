from abc import ABC, abstractmethod
from datetime import datetime

from app.modules.reporting.domain.entities import PeriodSummary, ReminderLogEntry
from app.modules.reporting.domain.exporters import BillingReportRow, ResidentReportRow
from app.modules.reporting.domain.outbox_policy import DebtorTarget


class BillingStatsQueryPort(ABC):
    @abstractmethod
    def get_billing_summary_stats(self, *, dot_thu_id: int | None = None) -> dict[str, object]: ...

    @abstractmethod
    def list_billing_report_rows(
        self, *, dot_thu_id: int | None = None
    ) -> list[BillingReportRow]: ...

    @abstractmethod
    def list_resident_report_rows(self) -> list[ResidentReportRow]: ...


class ReminderPeriodQueryPort(ABC):
    @abstractmethod
    def get_period_summary(self, dot_thu_id: int) -> PeriodSummary | None: ...

    @abstractmethod
    def list_debtors_for_period(self, dot_thu_id: int) -> list[DebtorTarget]: ...


class ReminderOutboxPort(ABC):
    @abstractmethod
    def count_sent_since(self, since: datetime) -> int: ...

    @abstractmethod
    def create_entry(
        self,
        *,
        dot_thu_id: int,
        ho_khau_id: int,
        email_nhan: str,
        tong_no_nhac: int,
        trang_thai: str,
    ) -> ReminderLogEntry: ...

    @abstractmethod
    def update_status(self, entry_id: int, trang_thai: str) -> None: ...

    @abstractmethod
    def list_by_dot_thu(self, dot_thu_id: int) -> list[ReminderLogEntry]: ...


class EmailSenderPort(ABC):
    @abstractmethod
    async def send_email(self, *, to_email: str, subject: str, body: str) -> None: ...


class DocumentExporterPort(ABC):
    @abstractmethod
    def export_billing_excel(self, rows: list[BillingReportRow], *, title: str) -> bytes: ...

    @abstractmethod
    def export_billing_pdf(self, rows: list[BillingReportRow], *, title: str) -> bytes: ...

    @abstractmethod
    def export_residents_excel(self, rows: list[ResidentReportRow], *, title: str) -> bytes: ...
