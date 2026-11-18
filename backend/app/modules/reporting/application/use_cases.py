import asyncio
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.modules.reporting.application.ports import (
    BillingStatsQueryPort,
    DocumentExporterPort,
    EmailSenderPort,
    ReminderOutboxPort,
    ReminderPeriodQueryPort,
)
from app.modules.reporting.domain.entities import ReminderLogEntry
from app.modules.reporting.domain.outbox_policy import (
    build_reminder_outbox_plan,
    render_reminder_email,
)
from app.shared.application.ports import AuditPort, UnitOfWorkPort
from app.shared.domain.exceptions import NotFoundError

logger = logging.getLogger("bluemoon.reporting")


@dataclass(frozen=True)
class ReportingConfig:
    daily_quota: int = 300
    rate_limit_per_sec: int = 2
    building_name: str = "Chung cư BlueMoon"
    management_board_name: str = "Ban Quản trị Chung cư BlueMoon"
    reminder_subject_prefix: str = "[BlueMoon-FMS]"


class ReportingUseCases:
    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        stats_query: BillingStatsQueryPort,
        reminder_query: ReminderPeriodQueryPort,
        outbox: ReminderOutboxPort,
        audit: AuditPort,
        exporter: DocumentExporterPort,
        config: ReportingConfig | None = None,
    ) -> None:
        cfg = config or ReportingConfig()
        self._uow = uow
        self._stats_query = stats_query
        self._reminder_query = reminder_query
        self._outbox = outbox
        self._audit = audit
        self._exporter = exporter
        self._daily_quota = cfg.daily_quota
        self._rate_limit_per_sec = max(1, cfg.rate_limit_per_sec)
        self._building_name = cfg.building_name
        self._management_board_name = cfg.management_board_name
        self._reminder_subject_prefix = cfg.reminder_subject_prefix

    def get_billing_stats(self, *, dot_thu_id: int | None = None) -> dict[str, object]:
        with self._uow:
            return self._stats_query.get_billing_summary_stats(dot_thu_id=dot_thu_id)

    def export_billing_xlsx(self, *, dot_thu_id: int | None = None) -> bytes:
        with self._uow:
            rows = self._stats_query.list_billing_report_rows(dot_thu_id=dot_thu_id)
        return self._exporter.export_billing_excel(
            rows,
            title=f"BÁO CÁO CÔNG NỢ & TÌNH HÌNH THU PHÍ – {self._building_name.upper()}",
        )

    def export_billing_pdf(self, *, dot_thu_id: int | None = None) -> bytes:
        with self._uow:
            rows = self._stats_query.list_billing_report_rows(dot_thu_id=dot_thu_id)
        return self._exporter.export_billing_pdf(
            rows,
            title=f"BÁO CÁO CÔNG NỢ & TÌNH HÌNH THU PHÍ – {self._building_name.upper()}",
        )

    def export_residents_xlsx(self) -> bytes:
        with self._uow:
            rows = self._stats_query.list_resident_report_rows()
        return self._exporter.export_residents_excel(
            rows,
            title=f"DANH SÁCH NHÂN KHẨU – {self._building_name.upper()}",
        )

    def list_reminders(self, *, dot_thu_id: int) -> list[ReminderLogEntry]:
        with self._uow:
            if self._reminder_query.get_period_summary(dot_thu_id) is None:
                raise NotFoundError("Không tìm thấy đợt thu.")
            return self._outbox.list_by_dot_thu(dot_thu_id)

    def queue_debt_reminders(
        self, *, actor_id: uuid.UUID, dot_thu_id: int, client_ip: str | None
    ) -> tuple[dict[str, object], list[tuple[int, str, str, str]]]:
        """Enqueue LICH_SU_NHAC_NO outbox entries (BR08) and return pending dispatch payloads."""
        now = datetime.now(UTC)
        day_start = now - timedelta(hours=24)

        with self._uow:
            dot = self._reminder_query.get_period_summary(dot_thu_id)
            if dot is None:
                raise NotFoundError("Không tìm thấy đợt thu.")

            debtors = self._reminder_query.list_debtors_for_period(dot_thu_id)
            sent_today = self._outbox.count_sent_since(day_start)
            planned, remaining_quota = build_reminder_outbox_plan(
                dot_trang_thai=dot.trang_thai,
                debtors=debtors,
                sent_today_count=sent_today,
                daily_quota=self._daily_quota,
            )

            dispatch_jobs: list[tuple[int, str, str, str]] = []
            queued_count = 0
            no_email_count = 0

            for item in planned:
                entry = self._outbox.create_entry(
                    dot_thu_id=dot.id,
                    ho_khau_id=item.ho_khau_id,
                    email_nhan=item.email_nhan or "N/A",
                    tong_no_nhac=item.tong_no_nhac,
                    trang_thai=item.trang_thai,
                )
                if item.trang_thai == "DANG_CHO":
                    queued_count += 1
                    subj, body = render_reminder_email(
                        ten_dot=dot.ten_dot,
                        han_nop=dot.han_nop,
                        ma_can_ho=item.ma_can_ho,
                        ma_ho_khau=item.ma_ho_khau,
                        ten_chu_ho=item.ten_chu_ho,
                        tong_no_nhac=item.tong_no_nhac,
                        subject_prefix=self._reminder_subject_prefix,
                        management_board_name=self._management_board_name,
                    )
                    dispatch_jobs.append((entry.id, item.email_nhan, subj, body))
                else:
                    no_email_count += 1

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="REMIND",
                doi_tuong=f"DOT_THU:{dot.id}",
                du_lieu_thay_doi={
                    "queued": queued_count,
                    "skipped_no_email": no_email_count,
                    "remaining_quota": remaining_quota,
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()

        summary = {
            "dot_thu_id": dot_thu_id,
            "queued": queued_count,
            "skipped_no_email": no_email_count,
            "remaining_quota": remaining_quota,
        }
        return summary, dispatch_jobs


async def process_outbox_jobs(
    *,
    uow_factory,  # type: ignore[no-untyped-def]
    outbox_repo_factory,  # type: ignore[no-untyped-def]
    sender: EmailSenderPort,
    jobs: list[tuple[int, str, str, str]],
    rate_limit_per_sec: int = 2,
) -> None:
    """Background worker delivering queued outbox emails with rate limiting (UC13)."""
    delay = 1.0 / max(1, rate_limit_per_sec)
    for idx, (entry_id, to_email, subject, body) in enumerate(jobs):
        if idx > 0:
            await asyncio.sleep(delay)
        new_status = "THANH_CONG"
        try:
            await sender.send_email(to_email=to_email, subject=subject, body=body)
        except Exception as exc:
            logger.warning("Failed sending reminder #%s: %s", entry_id, exc)
            new_status = "LOI_GUI"

        uow = uow_factory()
        repo: ReminderOutboxPort = outbox_repo_factory(uow)
        with uow:
            repo.update_status(entry_id, new_status)
            uow.commit()
