"""PostgreSQL repository adapters for billing domain entities."""

import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, func, or_, select

from app.modules.billing.adapters.outbound.models import (
    BangGiaBacThangORM,
    ChiSoDichVuORM,
    ChiTietPhieuThuORM,
    CongNoHoKhauORM,
    DotThuKhoanThuORM,
    DotThuORM,
    KhoanThuORM,
    PhieuThuORM,
)
from app.modules.billing.application.ports import (
    CongNoRepositoryPort,
    DotThuRepositoryPort,
    HouseholdContextQueryPort,
    KhoanThuRepositoryPort,
    MeterReadingRepositoryPort,
    PhieuThuRepositoryPort,
    VehicleRepositoryPort,
)
from app.modules.billing.domain.entities import (
    ApartmentRef,
    BillingPeriod,
    FeeType,
    HouseholdDebt,
    HouseholdRef,
    MeterReading,
    PeriodFeeSnapshot,
    PriceTierRecord,
    Receipt,
    ReceiptLine,
    Vehicle,
)
from app.modules.identity.adapters.outbound.models import TaiKhoanORM
from app.modules.residence.adapters.outbound.models import (
    CanHoORM,
    HoKhauORM,
    NhanKhauORM,
    PhuongTienORM,
)
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork


def _to_fee(row: KhoanThuORM) -> FeeType:
    return FeeType(
        id=row.id,
        ten_khoan_thu=row.ten_khoan_thu,
        loai=row.loai,
        cach_tinh=row.cach_tinh,
        loai_dich_vu=row.loai_dich_vu,
        don_gia_mac_dinh=int(row.don_gia_mac_dinh),
        don_vi=row.don_vi,
        is_active=row.is_active,
    )


def _to_tier(row: BangGiaBacThangORM) -> PriceTierRecord:
    return PriceTierRecord(
        id=row.id,
        khoan_thu_id=row.khoan_thu_id,
        doi_tuong=row.doi_tuong,
        bac_tu=row.bac_tu,
        bac_den=row.bac_den,
        don_gia=int(row.don_gia),
    )


def _to_period(row: DotThuORM) -> BillingPeriod:
    return BillingPeriod(
        id=row.id,
        ten_dot=row.ten_dot,
        ky_thang=row.ky_thang,
        ngay_bat_dau=row.ngay_bat_dau,
        han_nop=row.han_nop,
        trang_thai=row.trang_thai,
    )


def _to_snapshot(row: DotThuKhoanThuORM) -> PeriodFeeSnapshot:
    return PeriodFeeSnapshot(
        dot_thu_id=row.dot_thu_id,
        khoan_thu_id=row.khoan_thu_id,
        don_gia_ap_dung=int(row.don_gia_ap_dung),
        bang_gia_snapshot=row.bang_gia_snapshot,
    )


def _to_debt(row: CongNoHoKhauORM) -> HouseholdDebt:
    return HouseholdDebt(
        id=row.id,
        dot_thu_id=row.dot_thu_id,
        ho_khau_id=row.ho_khau_id,
        khoan_thu_id=row.khoan_thu_id,
        so_tien_phai_nop=int(row.so_tien_phai_nop),
        so_tien_da_nop=int(row.so_tien_da_nop),
        trang_thai=row.trang_thai,
    )


def _to_receipt(row: PhieuThuORM) -> Receipt:
    return Receipt(
        id=row.id,
        ma_phieu_thu=row.ma_phieu_thu,
        dot_thu_id=row.dot_thu_id,
        ho_khau_id=row.ho_khau_id,
        tong_tien_nop=int(row.tong_tien_nop),
        hinh_thuc_nop=row.hinh_thuc_nop,
        ngay_nop=row.ngay_nop,
        nguoi_thu_id=row.nguoi_thu_id,
        trang_thai=row.trang_thai,
        ly_do_huy=row.ly_do_huy,
        phieu_goc_id=row.phieu_goc_id,
        idempotency_key=row.idempotency_key,
    )


def _to_receipt_line(row: ChiTietPhieuThuORM) -> ReceiptLine:
    return ReceiptLine(
        id=row.id,
        phieu_thu_id=row.phieu_thu_id,
        cong_no_id=row.cong_no_id,
        khoan_thu_id=row.khoan_thu_id,
        so_tien_phan_bo=int(row.so_tien_phan_bo),
    )


def _to_apartment_ref(row: CanHoORM) -> ApartmentRef:
    return ApartmentRef(
        id=row.id,
        ma_can_ho=row.ma_can_ho,
        dien_tich_m2=Decimal(str(row.dien_tich_m2)),
    )


def _to_household_ref(row: HoKhauORM) -> HouseholdRef:
    return HouseholdRef(
        id=row.id,
        ma_ho_khau=row.ma_ho_khau,
        can_ho_id=row.can_ho_id,
        trang_thai=row.trang_thai,
    )


def _to_vehicle(row: PhuongTienORM) -> Vehicle:
    return Vehicle(
        id=row.id,
        ho_khau_id=row.ho_khau_id,
        loai_xe=row.loai_xe,
        bien_so=row.bien_so,
        ngay_bat_dau=row.ngay_bat_dau,
        trang_thai=row.trang_thai,
    )


def _to_meter(row: ChiSoDichVuORM) -> MeterReading:
    return MeterReading(
        id=row.id,
        can_ho_id=row.can_ho_id,
        ky_thang=row.ky_thang,
        loai_dich_vu=row.loai_dich_vu,
        chi_so_cu=row.chi_so_cu,
        chi_so_moi=row.chi_so_moi,
        ghi_chu_goi=row.ghi_chu_goi,
    )


class PostgresKhoanThuRepository(KhoanThuRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, khoan_thu_id: int) -> FeeType | None:
        row = self._uow.active_session.scalar(
            select(KhoanThuORM).where(KhoanThuORM.id == khoan_thu_id)
        )
        return _to_fee(row) if row is not None else None

    def list_all(self, *, is_active: bool | None = None) -> list[FeeType]:
        stmt = select(KhoanThuORM)
        if is_active is not None:
            stmt = stmt.where(KhoanThuORM.is_active == is_active)
        return [_to_fee(r) for r in self._uow.active_session.scalars(stmt.order_by(KhoanThuORM.id))]

    def list_tiers(self, khoan_thu_id: int) -> list[PriceTierRecord]:
        rows = self._uow.active_session.scalars(
            select(BangGiaBacThangORM)
            .where(BangGiaBacThangORM.khoan_thu_id == khoan_thu_id)
            .order_by(BangGiaBacThangORM.bac_tu, BangGiaBacThangORM.id)
        )
        return [_to_tier(r) for r in rows]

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
        return [_to_tier(r) for r in created]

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
        return _to_fee(row)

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
            return _to_fee(row)
        return fee


class PostgresDotThuRepository(DotThuRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, dot_thu_id: int) -> BillingPeriod | None:
        row = self._uow.active_session.scalar(select(DotThuORM).where(DotThuORM.id == dot_thu_id))
        return _to_period(row) if row is not None else None

    def list_all(self) -> list[BillingPeriod]:
        rows = self._uow.active_session.scalars(
            select(DotThuORM).order_by(DotThuORM.ngay_bat_dau.desc(), DotThuORM.id.desc())
        )
        return [_to_period(r) for r in rows]

    def list_dot_items(self, dot_thu_id: int) -> list[tuple[PeriodFeeSnapshot, FeeType]]:
        stmt = (
            select(DotThuKhoanThuORM, KhoanThuORM)
            .join(KhoanThuORM, DotThuKhoanThuORM.khoan_thu_id == KhoanThuORM.id)
            .where(DotThuKhoanThuORM.dot_thu_id == dot_thu_id)
            .order_by(KhoanThuORM.id)
        )
        return [(_to_snapshot(r[0]), _to_fee(r[1])) for r in self._uow.active_session.execute(stmt)]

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
        return _to_period(row)

    def save(self, dot_thu: BillingPeriod) -> BillingPeriod:
        row = self._uow.active_session.scalar(
            select(DotThuORM).where(DotThuORM.id == dot_thu.id)
        )
        if row is not None:
            row.trang_thai = dot_thu.trang_thai
            self._uow.active_session.flush()
            return _to_period(row)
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
        return _to_snapshot(row)


class PostgresCongNoRepository(CongNoRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def _base_household_stmt(self, ho_khau_id: int):
        return (
            select(CongNoHoKhauORM, DotThuORM, KhoanThuORM)
            .join(DotThuORM, CongNoHoKhauORM.dot_thu_id == DotThuORM.id)
            .join(KhoanThuORM, CongNoHoKhauORM.khoan_thu_id == KhoanThuORM.id)
            .where(CongNoHoKhauORM.ho_khau_id == ho_khau_id)
            .order_by(CongNoHoKhauORM.dot_thu_id.asc(), CongNoHoKhauORM.id.asc())
        )

    def list_by_household_for_update(
        self, ho_khau_id: int
    ) -> list[tuple[HouseholdDebt, BillingPeriod, FeeType]]:
        stmt = self._base_household_stmt(ho_khau_id).with_for_update(of=CongNoHoKhauORM)
        return [
            (_to_debt(r[0]), _to_period(r[1]), _to_fee(r[2]))
            for r in self._uow.active_session.execute(stmt).all()
        ]

    def list_by_household_readonly(
        self, ho_khau_id: int
    ) -> list[tuple[HouseholdDebt, BillingPeriod, FeeType]]:
        stmt = self._base_household_stmt(ho_khau_id)
        return [
            (_to_debt(r[0]), _to_period(r[1]), _to_fee(r[2]))
            for r in self._uow.active_session.execute(stmt).all()
        ]

    def list_by_dot_thu(
        self, dot_thu_id: int
    ) -> list[tuple[HouseholdDebt, HouseholdRef, ApartmentRef, FeeType]]:
        stmt = (
            select(CongNoHoKhauORM, HoKhauORM, CanHoORM, KhoanThuORM)
            .join(HoKhauORM, CongNoHoKhauORM.ho_khau_id == HoKhauORM.id)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
            .join(KhoanThuORM, CongNoHoKhauORM.khoan_thu_id == KhoanThuORM.id)
            .where(CongNoHoKhauORM.dot_thu_id == dot_thu_id)
            .order_by(CanHoORM.ma_can_ho.asc(), KhoanThuORM.id.asc())
        )
        return [
            (_to_debt(r[0]), _to_household_ref(r[1]), _to_apartment_ref(r[2]), _to_fee(r[3]))
            for r in self._uow.active_session.execute(stmt).all()
        ]

    def get_by_ids_for_update(
        self, cong_no_ids: list[int]
    ) -> dict[int, tuple[HouseholdDebt, BillingPeriod]]:
        if not cong_no_ids:
            return {}
        stmt = (
            select(CongNoHoKhauORM, DotThuORM)
            .join(DotThuORM, CongNoHoKhauORM.dot_thu_id == DotThuORM.id)
            .where(CongNoHoKhauORM.id.in_(cong_no_ids))
            .with_for_update(of=CongNoHoKhauORM)
        )
        return {
            r[0].id: (_to_debt(r[0]), _to_period(r[1]))
            for r in self._uow.active_session.execute(stmt).all()
        }

    def create(
        self,
        *,
        dot_thu_id: int,
        ho_khau_id: int,
        khoan_thu_id: int,
        so_tien_phai_nop: int,
        so_tien_da_nop: int = 0,
        trang_thai: str = "CHUA_NOP",
    ) -> HouseholdDebt:
        row = CongNoHoKhauORM(
            dot_thu_id=dot_thu_id,
            ho_khau_id=ho_khau_id,
            khoan_thu_id=khoan_thu_id,
            so_tien_phai_nop=so_tien_phai_nop,
            so_tien_da_nop=so_tien_da_nop,
            trang_thai=trang_thai,
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return _to_debt(row)

    def update_payment(
        self, *, cong_no_id: int, so_tien_da_nop: int, trang_thai: str
    ) -> HouseholdDebt:
        row = self._uow.active_session.scalar(
            select(CongNoHoKhauORM).where(CongNoHoKhauORM.id == cong_no_id)
        )
        assert row is not None
        row.so_tien_da_nop = so_tien_da_nop
        row.trang_thai = trang_thai
        self._uow.active_session.flush()
        return _to_debt(row)


class PostgresPhieuThuRepository(PhieuThuRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, phieu_thu_id: int) -> Receipt | None:
        row = self._uow.active_session.scalar(
            select(PhieuThuORM).where(PhieuThuORM.id == phieu_thu_id)
        )
        return _to_receipt(row) if row is not None else None

    def get_by_idempotency_key(self, key: str) -> Receipt | None:
        row = self._uow.active_session.scalar(
            select(PhieuThuORM).where(PhieuThuORM.idempotency_key == key)
        )
        return _to_receipt(row) if row is not None else None

    def list_paginated(
        self,
        *,
        ho_khau_id: int | None = None,
        dot_thu_id: int | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Receipt, HouseholdRef, ApartmentRef, BillingPeriod]], int]:
        stmt = (
            select(PhieuThuORM, HoKhauORM, CanHoORM, DotThuORM)
            .join(HoKhauORM, PhieuThuORM.ho_khau_id == HoKhauORM.id)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
            .join(DotThuORM, PhieuThuORM.dot_thu_id == DotThuORM.id)
        )
        if ho_khau_id is not None:
            stmt = stmt.where(PhieuThuORM.ho_khau_id == ho_khau_id)
        if dot_thu_id is not None:
            stmt = stmt.where(PhieuThuORM.dot_thu_id == dot_thu_id)
        if trang_thai:
            stmt = stmt.where(PhieuThuORM.trang_thai == trang_thai)

        total = int(
            self._uow.active_session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        )
        offset = (page - 1) * page_size
        rows = list(
            self._uow.active_session.execute(
                stmt.order_by(PhieuThuORM.ngay_nop.desc(), PhieuThuORM.id.desc())
                .offset(offset)
                .limit(page_size)
            ).all()
        )
        return [
            (_to_receipt(r[0]), _to_household_ref(r[1]), _to_apartment_ref(r[2]), _to_period(r[3]))
            for r in rows
        ], total

    def list_lines(self, phieu_thu_id: int) -> list[tuple[ReceiptLine, FeeType]]:
        stmt = (
            select(ChiTietPhieuThuORM, KhoanThuORM)
            .join(KhoanThuORM, ChiTietPhieuThuORM.khoan_thu_id == KhoanThuORM.id)
            .where(ChiTietPhieuThuORM.phieu_thu_id == phieu_thu_id)
            .order_by(ChiTietPhieuThuORM.id.asc())
        )
        return [
            (_to_receipt_line(r[0]), _to_fee(r[1]))
            for r in self._uow.active_session.execute(stmt).all()
        ]

    def create(
        self,
        *,
        ma_phieu_thu: str,
        dot_thu_id: int,
        ho_khau_id: int,
        tong_tien_nop: int,
        hinh_thuc_nop: str,
        nguoi_thu_id: uuid.UUID,
        trang_thai: str = "HIEU_LUC",
        idempotency_key: str | None = None,
    ) -> Receipt:
        row = PhieuThuORM(
            ma_phieu_thu=ma_phieu_thu,
            dot_thu_id=dot_thu_id,
            ho_khau_id=ho_khau_id,
            tong_tien_nop=tong_tien_nop,
            hinh_thuc_nop=hinh_thuc_nop,
            nguoi_thu_id=nguoi_thu_id,
            trang_thai=trang_thai,
            idempotency_key=idempotency_key,
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return _to_receipt(row)

    def save(self, phieu_thu: Receipt) -> Receipt:
        row = self._uow.active_session.scalar(
            select(PhieuThuORM).where(PhieuThuORM.id == phieu_thu.id)
        )
        if row is not None:
            row.ma_phieu_thu = phieu_thu.ma_phieu_thu
            row.trang_thai = phieu_thu.trang_thai
            row.ly_do_huy = phieu_thu.ly_do_huy
            self._uow.active_session.flush()
            return _to_receipt(row)
        return phieu_thu

    def create_line(
        self,
        *,
        phieu_thu_id: int,
        cong_no_id: int | None,
        khoan_thu_id: int,
        so_tien_phan_bo: int,
    ) -> ReceiptLine:
        row = ChiTietPhieuThuORM(
            phieu_thu_id=phieu_thu_id,
            cong_no_id=cong_no_id,
            khoan_thu_id=khoan_thu_id,
            so_tien_phan_bo=so_tien_phan_bo,
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return _to_receipt_line(row)


class PostgresHouseholdContextQuery(HouseholdContextQueryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def list_active_households(self) -> list[tuple[HouseholdRef, ApartmentRef]]:
        stmt = (
            select(HoKhauORM, CanHoORM)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
            .where(HoKhauORM.trang_thai == "HIEU_LUC")
            .order_by(CanHoORM.ma_can_ho.asc())
        )
        return [
            (_to_household_ref(r[0]), _to_apartment_ref(r[1]))
            for r in self._uow.active_session.execute(stmt).all()
        ]

    def get_household_detail(
        self, ho_khau_id: int
    ) -> tuple[HouseholdRef, ApartmentRef, str | None] | None:
        row = self._uow.active_session.execute(
            select(HoKhauORM, CanHoORM, NhanKhauORM.ho_ten)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
            .outerjoin(NhanKhauORM, HoKhauORM.chu_ho_id == NhanKhauORM.id)
            .where(HoKhauORM.id == ho_khau_id)
        ).first()
        if row is None:
            return None
        return _to_household_ref(row[0]), _to_apartment_ref(row[1]), row[2]

    def get_collector_name(self, tai_khoan_id: uuid.UUID) -> str | None:
        return self._uow.active_session.scalar(
            select(TaiKhoanORM.ho_ten).where(TaiKhoanORM.id == tai_khoan_id)
        )

    def get_apartment_by_code(self, ma_can_ho: str) -> ApartmentRef | None:
        row = self._uow.active_session.scalar(
            select(CanHoORM).where(CanHoORM.ma_can_ho == ma_can_ho.strip().upper())
        )
        return _to_apartment_ref(row) if row is not None else None

    def get_active_household_by_apartment(self, can_ho_id: int) -> HouseholdRef | None:
        row = self._uow.active_session.scalar(
            select(HoKhauORM).where(
                HoKhauORM.can_ho_id == can_ho_id, HoKhauORM.trang_thai == "HIEU_LUC"
            )
        )
        return _to_household_ref(row) if row is not None else None

    def get_household_by_code(self, ma_ho_khau: str) -> HouseholdRef | None:
        row = self._uow.active_session.scalar(
            select(HoKhauORM).where(HoKhauORM.ma_ho_khau == ma_ho_khau.strip().upper())
        )
        return _to_household_ref(row) if row is not None else None


class PostgresVehicleRepository(VehicleRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def list_active_vehicle_counts_by_household(self) -> dict[int, dict[str, int]]:
        rows = self._uow.active_session.execute(
            select(PhuongTienORM.ho_khau_id, PhuongTienORM.loai_xe, func.count(PhuongTienORM.id))
            .where(PhuongTienORM.trang_thai == "DANG_GUI")
            .group_by(PhuongTienORM.ho_khau_id, PhuongTienORM.loai_xe)
        ).all()
        result: dict[int, dict[str, int]] = defaultdict(dict)
        for hk_id, loai_xe, cnt in rows:
            result[int(hk_id)][str(loai_xe)] = int(cnt)
        return result

    def list_vehicles(
        self,
        *,
        ho_khau_id: int | None = None,
        loai_xe: str | None = None,
        trang_thai: str | None = None,
        q: str | None = None,
    ) -> list[tuple[Vehicle, HouseholdRef, ApartmentRef]]:
        stmt = (
            select(PhuongTienORM, HoKhauORM, CanHoORM)
            .join(HoKhauORM, PhuongTienORM.ho_khau_id == HoKhauORM.id)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
        )
        if ho_khau_id is not None:
            stmt = stmt.where(PhuongTienORM.ho_khau_id == ho_khau_id)
        if loai_xe:
            stmt = stmt.where(PhuongTienORM.loai_xe == loai_xe)
        if trang_thai:
            stmt = stmt.where(PhuongTienORM.trang_thai == trang_thai)
        if q:
            kw = f"%{q.strip()}%"
            stmt = stmt.where(or_(PhuongTienORM.bien_so.ilike(kw), CanHoORM.ma_can_ho.ilike(kw)))
        return [
            (_to_vehicle(r[0]), _to_household_ref(r[1]), _to_apartment_ref(r[2]))
            for r in self._uow.active_session.execute(
                stmt.order_by(CanHoORM.ma_can_ho, PhuongTienORM.id.desc())
            ).all()
        ]

    def get_vehicle_by_id(self, vehicle_id: int) -> Vehicle | None:
        row = self._uow.active_session.scalar(
            select(PhuongTienORM).where(PhuongTienORM.id == vehicle_id)
        )
        return _to_vehicle(row) if row is not None else None

    def get_active_vehicle_by_plate(self, bien_so: str) -> Vehicle | None:
        row = self._uow.active_session.scalar(
            select(PhuongTienORM).where(
                PhuongTienORM.bien_so == bien_so.strip().upper(),
                PhuongTienORM.trang_thai == "DANG_GUI",
            )
        )
        return _to_vehicle(row) if row is not None else None

    def create_vehicle(
        self,
        *,
        ho_khau_id: int,
        loai_xe: str,
        bien_so: str,
        ngay_bat_dau: date,
        trang_thai: str = "DANG_GUI",
    ) -> Vehicle:
        row = PhuongTienORM(
            ho_khau_id=ho_khau_id,
            loai_xe=loai_xe,
            bien_so=bien_so,
            ngay_bat_dau=ngay_bat_dau,
            trang_thai=trang_thai,
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return _to_vehicle(row)

    def save_vehicle(self, vehicle: Vehicle) -> Vehicle:
        row = self._uow.active_session.scalar(
            select(PhuongTienORM).where(PhuongTienORM.id == vehicle.id)
        )
        if row is not None:
            row.trang_thai = vehicle.trang_thai
            self._uow.active_session.flush()
            return _to_vehicle(row)
        return vehicle


class PostgresMeterReadingRepository(MeterReadingRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def list_meter_readings_for_period(self, ky_thang: str) -> dict[tuple[int, str], MeterReading]:
        rows = self._uow.active_session.scalars(
            select(ChiSoDichVuORM).where(ChiSoDichVuORM.ky_thang == ky_thang)
        )
        return {(r.can_ho_id, r.loai_dich_vu): _to_meter(r) for r in rows}

    def list_meter_readings(
        self,
        *,
        ky_thang: str | None = None,
        loai_dich_vu: str | None = None,
        q: str | None = None,
    ) -> list[tuple[MeterReading, ApartmentRef]]:
        stmt = select(ChiSoDichVuORM, CanHoORM).join(
            CanHoORM, ChiSoDichVuORM.can_ho_id == CanHoORM.id
        )
        if ky_thang:
            stmt = stmt.where(ChiSoDichVuORM.ky_thang == ky_thang)
        if loai_dich_vu:
            stmt = stmt.where(ChiSoDichVuORM.loai_dich_vu == loai_dich_vu)
        if q:
            stmt = stmt.where(CanHoORM.ma_can_ho.ilike(f"%{q.strip()}%"))
        return [
            (_to_meter(r[0]), _to_apartment_ref(r[1]))
            for r in self._uow.active_session.execute(
                stmt.order_by(ChiSoDichVuORM.ky_thang.desc(), CanHoORM.ma_can_ho.asc())
            ).all()
        ]

    def upsert_meter_reading(
        self,
        *,
        can_ho_id: int,
        ky_thang: str,
        loai_dich_vu: str,
        chi_so_cu: int,
        chi_so_moi: int,
        ghi_chu_goi: str | None,
    ) -> MeterReading:
        existing = self._uow.active_session.scalar(
            select(ChiSoDichVuORM).where(
                ChiSoDichVuORM.can_ho_id == can_ho_id,
                ChiSoDichVuORM.ky_thang == ky_thang,
                ChiSoDichVuORM.loai_dich_vu == loai_dich_vu,
            )
        )
        if existing is not None:
            existing.chi_so_cu = chi_so_cu
            existing.chi_so_moi = chi_so_moi
            existing.ghi_chu_goi = ghi_chu_goi
            self._uow.active_session.flush()
            return _to_meter(existing)
        row = ChiSoDichVuORM(
            can_ho_id=can_ho_id,
            ky_thang=ky_thang,
            loai_dich_vu=loai_dich_vu,
            chi_so_cu=chi_so_cu,
            chi_so_moi=chi_so_moi,
            ghi_chu_goi=ghi_chu_goi,
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return _to_meter(row)
