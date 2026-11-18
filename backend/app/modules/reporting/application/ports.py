from abc import ABC, abstractmethod
from datetime import datetime

from app.modules.billing.adapters.outbound.models import DotThuORM
from app.modules.reporting.adapters.outbound.models import LichSuNhacNoORM
from app.modules.reporting.domain.exporters import BillingReportRow, ResidentReportRow
from app.modules.reporting.domain.outbox_policy import DebtorTarget


class ReportingQueryPort(ABC):
    @abstractmethod
    def get_billing_summary_stats(self, *, dot_thu_id: int | None = None) -> dict[str, object]: ...

    @abstractmethod
    def list_billing_report_rows(
        self, *, dot_thu_id: int | None = None
    ) -> list[BillingReportRow]: ...

    @abstractmethod
    def list_resident_report_rows(self) -> list[ResidentReportRow]: ...

    @abstractmethod
    def get_dot_thu(self, dot_thu_id: int) -> DotThuORM | None: ...

    @abstractmethod
    def list_debtors_for_period(self, dot_thu_id: int) -> list[DebtorTarget]: ...


class ReminderOutboxPort(ABC):
    @abstractmethod
    def count_sent_since(self, since: datetime) -> int: ...

    @abstractmethod
    def add(self, entry: LichSuNhacNoORM) -> None: ...

    @abstractmethod
    def get_by_id(self, entry_id: int) -> LichSuNhacNoORM | None: ...

    @abstractmethod
    def list_by_dot_thu(self, dot_thu_id: int) -> list[LichSuNhacNoORM]: ...

    @abstractmethod
    def flush(self) -> None: ...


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
