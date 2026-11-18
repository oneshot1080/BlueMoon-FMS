"""PostgreSQL repositories for fee catalog and billing periods."""

from datetime import date

from sqlalchemy import delete, select

from app.modules.billing.adapters.outbound.mappers import (
    to_fee,
    to_period,
    to_snapshot,
    to_tier,
)
from app.modules.billing.adapters.outbound.models import (
    BangGiaBacThangORM,
    DotThuKhoanThuORM,
    DotThuORM,
    KhoanThuORM,
)
from app.modules.billing.application.ports import DotThuRepositoryPort, KhoanThuRepositoryPort
from app.modules.billing.domain.entities import (
    BillingPeriod,
    FeeType,
    PeriodFeeSnapshot,
    PriceTierRecord,
)
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork


class PostgresKhoanThuRepository(KhoanThuRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, khoan_thu_id: int) -> FeeType | None:
        row = self._uow.active_session.scalar(
            select(KhoanThuORM).where(KhoanThuORM.id == khoan_thu_id)
        )
        return to_fee(row) if row is not None else None

    def list_all(self, *, is_active: bool | None = None) -> list[FeeType]:
        stmt = select(KhoanThuORM)
        if is_active is not None:
            stmt = stmt.where(KhoanThuORM.is_active == is_active)
        return [to_fee(r) for r in self._uow.active_session.scalars(stmt.order_by(KhoanThuORM.id))]

    def list_tiers(self, khoan_thu_id: int) -> list[PriceTierRecord]:
        rows = self._uow.active_session.scalars(
            select(BangGiaBacThangORM)
            .where(BangGiaBacThangORM.khoan_thu_id == khoan_thu_id)
            .order_by(BangGiaBacThangORM.bac_tu, BangGiaBacThangORM.id)
        )
        return [to_tier(r) for r in rows]

    def replace_tiers(
        self, khoan_thu_id: int, tiers: list[PriceTierRecord]
    ) -> list[PriceTierRecord]:
        session = self._uow.active_session
        session.execute(
            delete(BangGiaBacThangORM).where(BangGiaBacThangORM.khoan_thu_id == khoan_thu_id)
        )
        created: list[BangGiaBacThangORM] = []
        for t in tiers:
            row = BangGiaBacThangORM(
                khoan_thu_id=khoan_thu_id,
                doi_tuong=t.doi_tuong,
                bac_tu=t.bac_tu,
                bac_den=t.bac_den,
                don_gia=t.don_gia,
            )
            session.add(row)
            created.append(row)
        session.flush()
        return [to_tier(r) for r in created]

    def create(
        self,
        *,
        ten_khoan_thu: str,
        loai: str,
        cach_tinh: str,
        loai_dich_vu: str | None,
        don_gia_mac_dinh: int,
        don_vi: str | None,
        is_active: bool = True,
    ) -> FeeType:
        row = KhoanThuORM(
            ten_khoan_thu=ten_khoan_thu,
            loai=loai,
            cach_tinh=cach_tinh,
            loai_dich_vu=loai_dich_vu,
            don_gia_mac_dinh=don_gia_mac_dinh,
            don_vi=don_vi,
            is_active=is_active,
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return to_fee(row)

    def save(self, fee: FeeType) -> FeeType:
        row = self._uow.active_session.scalar(
            select(KhoanThuORM).where(KhoanThuORM.id == fee.id)
        )
        if row is not None:
            row.ten_khoan_thu = fee.ten_khoan_thu
            row.don_gia_mac_dinh = fee.don_gia_mac_dinh
            row.don_vi = fee.don_vi
            row.is_active = fee.is_active
            self._uow.active_session.flush()
            return to_fee(row)
        return fee


class PostgresDotThuRepository(DotThuRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, dot_thu_id: int) -> BillingPeriod | None:
        row = self._uow.active_session.scalar(select(DotThuORM).where(DotThuORM.id == dot_thu_id))
        return to_period(row) if row is not None else None

    def list_all(self) -> list[BillingPeriod]:
        rows = self._uow.active_session.scalars(
            select(DotThuORM).order_by(DotThuORM.ngay_bat_dau.desc(), DotThuORM.id.desc())
        )
        return [to_period(r) for r in rows]

    def list_dot_items(self, dot_thu_id: int) -> list[tuple[PeriodFeeSnapshot, FeeType]]:
        stmt = (
            select(DotThuKhoanThuORM, KhoanThuORM)
            .join(KhoanThuORM, DotThuKhoanThuORM.khoan_thu_id == KhoanThuORM.id)
            .where(DotThuKhoanThuORM.dot_thu_id == dot_thu_id)
            .order_by(KhoanThuORM.id)
        )
        return [(to_snapshot(r[0]), to_fee(r[1])) for r in self._uow.active_session.execute(stmt)]

    def create(
        self,
        *,
        ten_dot: str,
        ky_thang: str | None,
        ngay_bat_dau: date,
        han_nop: date,
        trang_thai: str = "DANG_THU",
    ) -> BillingPeriod:
        row = DotThuORM(
            ten_dot=ten_dot,
            ky_thang=ky_thang,
            ngay_bat_dau=ngay_bat_dau,
            han_nop=han_nop,
            trang_thai=trang_thai,
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return to_period(row)

    def save(self, dot_thu: BillingPeriod) -> BillingPeriod:
        row = self._uow.active_session.scalar(
            select(DotThuORM).where(DotThuORM.id == dot_thu.id)
        )
        if row is not None:
            row.trang_thai = dot_thu.trang_thai
            self._uow.active_session.flush()
            return to_period(row)
        return dot_thu

    def add_dot_item(
        self,
        *,
        dot_thu_id: int,
        khoan_thu_id: int,
        don_gia_ap_dung: int,
        bang_gia_snapshot: list[dict[str, object]] | dict[str, object] | None = None,
    ) -> PeriodFeeSnapshot:
        row = DotThuKhoanThuORM(
            dot_thu_id=dot_thu_id,
            khoan_thu_id=khoan_thu_id,
            don_gia_ap_dung=don_gia_ap_dung,
            bang_gia_snapshot=bang_gia_snapshot,
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return to_snapshot(row)
