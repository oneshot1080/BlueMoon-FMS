from collections import defaultdict
from datetime import datetime

from sqlalchemy import func, select

from app.modules.billing.adapters.outbound.models import (
    CongNoHoKhauORM,
    DotThuORM,
    KhoanThuORM,
)
from app.modules.reporting.adapters.outbound.models import LichSuNhacNoORM
from app.modules.reporting.application.ports import (
    BillingStatsQueryPort,
    ReminderOutboxPort,
    ReminderPeriodQueryPort,
)
from app.modules.reporting.domain.entities import PeriodSummary, ReminderLogEntry
from app.modules.reporting.domain.exporters import BillingReportRow, ResidentReportRow
from app.modules.reporting.domain.outbox_policy import DebtorTarget
from app.modules.residence.adapters.outbound.models import CanHoORM, HoKhauORM, NhanKhauORM
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork
from app.shared.domain.pii_masker import mask_cccd_from_last4


class PostgresReportingQuery(BillingStatsQueryPort, ReminderPeriodQueryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_billing_summary_stats(self, *, dot_thu_id: int | None = None) -> dict[str, object]:
        stmt = (
            select(CongNoHoKhauORM, DotThuORM, HoKhauORM, CanHoORM, KhoanThuORM)
            .join(DotThuORM, CongNoHoKhauORM.dot_thu_id == DotThuORM.id)
            .join(HoKhauORM, CongNoHoKhauORM.ho_khau_id == HoKhauORM.id)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
            .join(KhoanThuORM, CongNoHoKhauORM.khoan_thu_id == KhoanThuORM.id)
        )
        if dot_thu_id is not None:
            stmt = stmt.where(CongNoHoKhauORM.dot_thu_id == dot_thu_id)

        rows = self._uow.active_session.execute(stmt).all()
        total_due = 0
        total_paid = 0
        by_period: dict[int, dict[str, object]] = {}
        by_household: dict[int, dict[str, object]] = {}

        for cn, dt, hk, apt, _kt in rows:
            due = int(cn.so_tien_phai_nop)
            paid = int(cn.so_tien_da_nop)
            rem = max(0, due - paid)
            total_due += due
            total_paid += paid

            p_entry = by_period.setdefault(
                dt.id,
                {
                    "dot_thu_id": dt.id,
                    "ten_dot": dt.ten_dot,
                    "trang_thai": dt.trang_thai,
                    "phai_thu": 0,
                    "da_thu": 0,
                    "con_lai": 0,
                },
            )
            p_entry["phai_thu"] = int(p_entry["phai_thu"]) + due  # type: ignore[arg-type]
            p_entry["da_thu"] = int(p_entry["da_thu"]) + paid  # type: ignore[arg-type]
            p_entry["con_lai"] = int(p_entry["con_lai"]) + rem  # type: ignore[arg-type]

            if rem > 0:
                h_entry = by_household.setdefault(
                    hk.id,
                    {
                        "ho_khau_id": hk.id,
                        "ma_ho_khau": hk.ma_ho_khau,
                        "ma_can_ho": apt.ma_can_ho,
                        "con_lai": 0,
                    },
                )
                h_entry["con_lai"] = int(h_entry["con_lai"]) + rem  # type: ignore[arg-type]

        total_remaining = max(0, total_due - total_paid)
        rate = round((total_paid / total_due * 100), 1) if total_due > 0 else 0.0
        top_debtors = sorted(
            by_household.values(),
            key=lambda x: int(x["con_lai"]),
            reverse=True,  # type: ignore[arg-type]
        )[:10]

        return {
            "total_due": total_due,
            "total_paid": total_paid,
            "total_remaining": total_remaining,
            "collection_rate_pct": rate,
            "by_period": sorted(
                by_period.values(),
                key=lambda x: int(x["dot_thu_id"]),
                reverse=True,  # type: ignore[arg-type]
            ),
            "top_debtors": top_debtors,
        }

    def list_billing_report_rows(self, *, dot_thu_id: int | None = None) -> list[BillingReportRow]:
        stmt = (
            select(CongNoHoKhauORM, DotThuORM, HoKhauORM, CanHoORM, KhoanThuORM)
            .join(DotThuORM, CongNoHoKhauORM.dot_thu_id == DotThuORM.id)
            .join(HoKhauORM, CongNoHoKhauORM.ho_khau_id == HoKhauORM.id)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
            .join(KhoanThuORM, CongNoHoKhauORM.khoan_thu_id == KhoanThuORM.id)
            .order_by(DotThuORM.id.desc(), CanHoORM.ma_can_ho.asc(), KhoanThuORM.id.asc())
        )
        if dot_thu_id is not None:
            stmt = stmt.where(CongNoHoKhauORM.dot_thu_id == dot_thu_id)
        rows = self._uow.active_session.execute(stmt).all()
        return [
            BillingReportRow(
                ten_dot=dt.ten_dot,
                ma_can_ho=apt.ma_can_ho,
                ma_ho_khau=hk.ma_ho_khau,
                ten_khoan_thu=kt.ten_khoan_thu,
                so_tien_phai_nop=int(cn.so_tien_phai_nop),
                so_tien_da_nop=int(cn.so_tien_da_nop),
                con_lai=max(0, int(cn.so_tien_phai_nop) - int(cn.so_tien_da_nop)),
                trang_thai=cn.trang_thai,
            )
            for cn, dt, hk, apt, kt in rows
        ]

    def list_resident_report_rows(self) -> list[ResidentReportRow]:
        stmt = (
            select(NhanKhauORM, HoKhauORM, CanHoORM)
            .join(HoKhauORM, NhanKhauORM.ho_khau_id == HoKhauORM.id)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
            .order_by(CanHoORM.ma_can_ho.asc(), NhanKhauORM.id.asc())
        )
        rows = self._uow.active_session.execute(stmt).all()
        return [
            ResidentReportRow(
                ma_can_ho=apt.ma_can_ho,
                ma_ho_khau=hk.ma_ho_khau,
                ho_ten=nk.ho_ten,
                ngay_sinh=nk.ngay_sinh.strftime("%d/%m/%Y"),
                gioi_tinh=nk.gioi_tinh,
                quan_he_chu_ho=nk.quan_he_chu_ho or "",
                trang_thai=nk.trang_thai,
                so_cccd_masked=mask_cccd_from_last4(nk.so_cccd_last4) or "",
            )
            for nk, hk, apt in rows
        ]

    def get_period_summary(self, dot_thu_id: int) -> PeriodSummary | None:
        row = self._uow.active_session.scalar(select(DotThuORM).where(DotThuORM.id == dot_thu_id))
        if row is None:
            return None
        return PeriodSummary(
            id=row.id, ten_dot=row.ten_dot, trang_thai=row.trang_thai, han_nop=row.han_nop
        )

    def list_debtors_for_period(self, dot_thu_id: int) -> list[DebtorTarget]:
        stmt = (
            select(CongNoHoKhauORM, HoKhauORM, CanHoORM, NhanKhauORM)
            .join(HoKhauORM, CongNoHoKhauORM.ho_khau_id == HoKhauORM.id)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
            .outerjoin(NhanKhauORM, HoKhauORM.chu_ho_id == NhanKhauORM.id)
            .where(CongNoHoKhauORM.dot_thu_id == dot_thu_id)
        )
        rows = self._uow.active_session.execute(stmt).all()
        totals: dict[int, int] = defaultdict(int)
        meta: dict[int, tuple[HoKhauORM, CanHoORM, NhanKhauORM | None]] = {}
        for cn, hk, apt, head in rows:
            rem = max(0, int(cn.so_tien_phai_nop) - int(cn.so_tien_da_nop))
            totals[hk.id] += rem
            meta[hk.id] = (hk, apt, head)

        return [
            DebtorTarget(
                ho_khau_id=hk_id,
                ma_ho_khau=hk.ma_ho_khau,
                ma_can_ho=apt.ma_can_ho,
                ten_chu_ho=head.ho_ten if head else None,
                email_lien_he=head.email_lien_he if head else None,
                tong_no_con_lai=rem,
            )
            for hk_id, rem in totals.items()
            for hk, apt, head in [meta[hk_id]]
            if rem > 0
        ]


class PostgresReminderOutboxRepository(ReminderOutboxPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def count_sent_since(self, since: datetime) -> int:
        return int(
            self._uow.active_session.scalar(
                select(func.count(LichSuNhacNoORM.id)).where(
                    LichSuNhacNoORM.thoi_diem_gui >= since,
                    LichSuNhacNoORM.trang_thai.in_(("DANG_CHO", "THANH_CONG")),
                )
            )
            or 0
        )

    def create_entry(
        self,
        *,
        dot_thu_id: int,
        ho_khau_id: int,
        email_nhan: str,
        tong_no_nhac: int,
        trang_thai: str,
    ) -> ReminderLogEntry:
        row = LichSuNhacNoORM(
            dot_thu_id=dot_thu_id,
            ho_khau_id=ho_khau_id,
            email_nhan=email_nhan,
            tong_no_nhac=tong_no_nhac,
            trang_thai=trang_thai,
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return ReminderLogEntry(
            id=row.id,
            dot_thu_id=row.dot_thu_id,
            ho_khau_id=row.ho_khau_id,
            email_nhan=row.email_nhan,
            tong_no_nhac=int(row.tong_no_nhac),
            trang_thai=row.trang_thai,
            thoi_diem_gui=row.thoi_diem_gui,
        )

    def update_status(self, entry_id: int, trang_thai: str) -> None:
        row = self._uow.active_session.scalar(
            select(LichSuNhacNoORM).where(LichSuNhacNoORM.id == entry_id)
        )
        if row is not None:
            row.trang_thai = trang_thai

    def list_by_dot_thu(self, dot_thu_id: int) -> list[ReminderLogEntry]:
        rows = self._uow.active_session.scalars(
            select(LichSuNhacNoORM)
            .where(LichSuNhacNoORM.dot_thu_id == dot_thu_id)
            .order_by(LichSuNhacNoORM.id.desc())
        )
        return [
            ReminderLogEntry(
                id=row.id,
                dot_thu_id=row.dot_thu_id,
                ho_khau_id=row.ho_khau_id,
                email_nhan=row.email_nhan,
                tong_no_nhac=int(row.tong_no_nhac),
                trang_thai=row.trang_thai,
                thoi_diem_gui=row.thoi_diem_gui,
            )
            for row in rows
        ]
