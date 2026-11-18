"""PostgreSQL repositories for household context queries, vehicles, and utility meters."""

import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import func, or_, select

from app.modules.billing.adapters.outbound.mappers import to_meter
from app.modules.billing.adapters.outbound.models import ChiSoDichVuORM
from app.modules.billing.application.ports import (
    HouseholdContextQueryPort,
    MeterReadingRepositoryPort,
    VehicleRepositoryPort,
)
from app.modules.billing.domain.entities import ApartmentRef, HouseholdRef, MeterReading, Vehicle
from app.modules.identity.adapters.outbound.models import TaiKhoanORM
from app.modules.residence.adapters.outbound.models import (
    CanHoORM,
    HoKhauORM,
    NhanKhauORM,
    PhuongTienORM,
)
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork


def to_apartment_ref(row: CanHoORM) -> ApartmentRef:
    return ApartmentRef(
        id=row.id,
        ma_can_ho=row.ma_can_ho,
        dien_tich_m2=Decimal(str(row.dien_tich_m2)),
    )


def to_household_ref(row: HoKhauORM) -> HouseholdRef:
    return HouseholdRef(
        id=row.id,
        ma_ho_khau=row.ma_ho_khau,
        can_ho_id=row.can_ho_id,
        trang_thai=row.trang_thai,
    )


def to_vehicle(row: PhuongTienORM) -> Vehicle:
    return Vehicle(
        id=row.id,
        ho_khau_id=row.ho_khau_id,
        loai_xe=row.loai_xe,
        bien_so=row.bien_so,
        ngay_bat_dau=row.ngay_bat_dau,
        trang_thai=row.trang_thai,
    )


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
            (to_household_ref(r[0]), to_apartment_ref(r[1]))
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
        return to_household_ref(row[0]), to_apartment_ref(row[1]), row[2]

    def get_collector_name(self, tai_khoan_id: uuid.UUID) -> str | None:
        return self._uow.active_session.scalar(
            select(TaiKhoanORM.ho_ten).where(TaiKhoanORM.id == tai_khoan_id)
        )

    def get_apartment_by_code(self, ma_can_ho: str) -> ApartmentRef | None:
        row = self._uow.active_session.scalar(
            select(CanHoORM).where(CanHoORM.ma_can_ho == ma_can_ho.strip().upper())
        )
        return to_apartment_ref(row) if row is not None else None

    def get_active_household_by_apartment(self, can_ho_id: int) -> HouseholdRef | None:
        row = self._uow.active_session.scalar(
            select(HoKhauORM).where(
                HoKhauORM.can_ho_id == can_ho_id, HoKhauORM.trang_thai == "HIEU_LUC"
            )
        )
        return to_household_ref(row) if row is not None else None

    def get_household_by_code(self, ma_ho_khau: str) -> HouseholdRef | None:
        row = self._uow.active_session.scalar(
            select(HoKhauORM).where(HoKhauORM.ma_ho_khau == ma_ho_khau.strip().upper())
        )
        return to_household_ref(row) if row is not None else None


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
            (to_vehicle(r[0]), to_household_ref(r[1]), to_apartment_ref(r[2]))
            for r in self._uow.active_session.execute(
                stmt.order_by(CanHoORM.ma_can_ho, PhuongTienORM.id.desc())
            ).all()
        ]

    def get_vehicle_by_id(self, vehicle_id: int) -> Vehicle | None:
        row = self._uow.active_session.scalar(
            select(PhuongTienORM).where(PhuongTienORM.id == vehicle_id)
        )
        return to_vehicle(row) if row is not None else None

    def get_active_vehicle_by_plate(self, bien_so: str) -> Vehicle | None:
        row = self._uow.active_session.scalar(
            select(PhuongTienORM).where(
                PhuongTienORM.bien_so == bien_so.strip().upper(),
                PhuongTienORM.trang_thai == "DANG_GUI",
            )
        )
        return to_vehicle(row) if row is not None else None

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
        return to_vehicle(row)

    def save_vehicle(self, vehicle: Vehicle) -> Vehicle:
        row = self._uow.active_session.scalar(
            select(PhuongTienORM).where(PhuongTienORM.id == vehicle.id)
        )
        if row is not None:
            row.trang_thai = vehicle.trang_thai
            self._uow.active_session.flush()
            return to_vehicle(row)
        return vehicle


class PostgresMeterReadingRepository(MeterReadingRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def list_meter_readings_for_period(self, ky_thang: str) -> dict[tuple[int, str], MeterReading]:
        rows = self._uow.active_session.scalars(
            select(ChiSoDichVuORM).where(ChiSoDichVuORM.ky_thang == ky_thang)
        )
        return {(r.can_ho_id, r.loai_dich_vu): to_meter(r) for r in rows}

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
            (to_meter(r[0]), to_apartment_ref(r[1]))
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
            return to_meter(existing)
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
        return to_meter(row)
