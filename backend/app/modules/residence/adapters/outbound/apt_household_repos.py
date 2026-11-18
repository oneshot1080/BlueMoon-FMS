"""PostgreSQL repositories and mappers for apartments and households."""

import uuid
from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased

from app.modules.residence.adapters.outbound.models import (
    CanHoORM,
    HoKhauORM,
    LichSuHoKhauORM,
    NhanKhauORM,
    TamTruTamVangORM,
)
from app.modules.residence.application.ports import CanHoRepositoryPort, HoKhauRepositoryPort
from app.modules.residence.domain.entities import (
    Apartment,
    Household,
    HouseholdHistory,
    Resident,
    TempResidenceRecord,
)
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork


def to_apartment(row: CanHoORM) -> Apartment:
    return Apartment(
        id=row.id,
        ma_can_ho=row.ma_can_ho,
        tang=row.tang,
        dien_tich_m2=float(row.dien_tich_m2),
        trang_thai=row.trang_thai,
    )


def to_household(row: HoKhauORM) -> Household:
    return Household(
        id=row.id,
        ma_ho_khau=row.ma_ho_khau,
        can_ho_id=row.can_ho_id,
        chu_ho_id=row.chu_ho_id,
        ngay_lap=row.ngay_lap,
        trang_thai=row.trang_thai,
        ghi_chu=row.ghi_chu,
    )


def to_resident(row: NhanKhauORM) -> Resident:
    return Resident(
        id=row.id,
        ho_khau_id=row.ho_khau_id,
        ho_ten=row.ho_ten,
        ngay_sinh=row.ngay_sinh,
        gioi_tinh=row.gioi_tinh,
        so_cccd_enc=row.so_cccd_enc,
        so_cccd_hmac=row.so_cccd_hmac,
        so_cccd_last4=row.so_cccd_last4,
        quan_he_chu_ho=row.quan_he_chu_ho,
        email_lien_he=row.email_lien_he,
        trang_thai=row.trang_thai,
    )


def to_temp_record(row: TamTruTamVangORM) -> TempResidenceRecord:
    return TempResidenceRecord(
        id=row.id,
        nhan_khau_id=row.nhan_khau_id,
        can_ho_id=row.can_ho_id,
        ho_ten_khach=row.ho_ten_khach,
        so_cccd_khach_enc=row.so_cccd_khach_enc,
        so_cccd_khach_last4=row.so_cccd_khach_last4,
        loai=row.loai,
        tu_ngay=row.tu_ngay,
        den_ngay=row.den_ngay,
        ly_do=row.ly_do,
        trang_thai=row.trang_thai,
    )


class PostgresCanHoRepository(CanHoRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, can_ho_id: int) -> Apartment | None:
        row = self._uow.active_session.scalar(select(CanHoORM).where(CanHoORM.id == can_ho_id))
        return to_apartment(row) if row is not None else None

    def get_by_code(self, ma_can_ho: str) -> Apartment | None:
        row = self._uow.active_session.scalar(
            select(CanHoORM).where(CanHoORM.ma_can_ho == ma_can_ho)
        )
        return to_apartment(row) if row is not None else None

    def list_all(self, *, trang_thai: str | None = None, q: str | None = None) -> list[Apartment]:
        stmt = select(CanHoORM)
        if trang_thai:
            stmt = stmt.where(CanHoORM.trang_thai == trang_thai)
        if q:
            stmt = stmt.where(CanHoORM.ma_can_ho.ilike(f"%{q.strip()}%"))
        rows = self._uow.active_session.scalars(stmt.order_by(CanHoORM.ma_can_ho))
        return [to_apartment(row) for row in rows]

    def create(
        self, *, ma_can_ho: str, tang: int, dien_tich_m2: float, trang_thai: str
    ) -> Apartment:
        row = CanHoORM(
            ma_can_ho=ma_can_ho, tang=tang, dien_tich_m2=dien_tich_m2, trang_thai=trang_thai
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return to_apartment(row)

    def save(self, apartment: Apartment) -> None:
        row = self._uow.active_session.scalar(select(CanHoORM).where(CanHoORM.id == apartment.id))
        if row is None:
            return
        row.trang_thai = apartment.trang_thai
        row.tang = apartment.tang
        row.dien_tich_m2 = apartment.dien_tich_m2


class PostgresHoKhauRepository(HoKhauRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, ho_khau_id: int) -> Household | None:
        row = self._uow.active_session.scalar(select(HoKhauORM).where(HoKhauORM.id == ho_khau_id))
        return to_household(row) if row is not None else None

    def get_active_by_apartment(self, can_ho_id: int) -> Household | None:
        row = self._uow.active_session.scalar(
            select(HoKhauORM).where(
                HoKhauORM.can_ho_id == can_ho_id, HoKhauORM.trang_thai == "HIEU_LUC"
            )
        )
        return to_household(row) if row is not None else None

    def count_by_apartment(self, can_ho_id: int) -> int:
        return int(
            self._uow.active_session.scalar(
                select(func.count(HoKhauORM.id)).where(HoKhauORM.can_ho_id == can_ho_id)
            )
            or 0
        )

    def count_active(self) -> int:
        return int(
            self._uow.active_session.scalar(
                select(func.count(HoKhauORM.id)).where(HoKhauORM.trang_thai == "HIEU_LUC")
            )
            or 0
        )

    def list_paginated(
        self,
        *,
        q: str | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Household, Apartment, Resident | None]], int]:
        chu_ho = aliased(NhanKhauORM)
        stmt = (
            select(HoKhauORM, CanHoORM, chu_ho)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
            .outerjoin(chu_ho, HoKhauORM.chu_ho_id == chu_ho.id)
        )
        if trang_thai:
            stmt = stmt.where(HoKhauORM.trang_thai == trang_thai)
        if q:
            kw = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    HoKhauORM.ma_ho_khau.ilike(kw),
                    CanHoORM.ma_can_ho.ilike(kw),
                    chu_ho.ho_ten.ilike(kw),
                )
            )
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = int(self._uow.active_session.scalar(count_stmt) or 0)
        offset = (page - 1) * page_size
        rows = list(
            self._uow.active_session.execute(
                stmt.order_by(CanHoORM.ma_can_ho, HoKhauORM.id).offset(offset).limit(page_size)
            ).all()
        )
        return [
            (to_household(r[0]), to_apartment(r[1]), to_resident(r[2]) if r[2] else None)
            for r in rows
        ], total

    def create(
        self,
        *,
        ma_ho_khau: str,
        can_ho_id: int,
        chu_ho_id: int | None,
        ngay_lap: date,
        trang_thai: str,
        ghi_chu: str | None,
    ) -> Household:
        row = HoKhauORM(
            ma_ho_khau=ma_ho_khau,
            can_ho_id=can_ho_id,
            chu_ho_id=chu_ho_id,
            ngay_lap=ngay_lap,
            trang_thai=trang_thai,
            ghi_chu=ghi_chu,
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return to_household(row)

    def save(self, household: Household) -> None:
        row = self._uow.active_session.scalar(select(HoKhauORM).where(HoKhauORM.id == household.id))
        if row is None:
            return
        row.chu_ho_id = household.chu_ho_id
        row.trang_thai = household.trang_thai
        row.ghi_chu = household.ghi_chu

    def add_history(
        self,
        *,
        ho_khau_id: int,
        loai_bien_dong: str,
        noi_dung: str,
        nguoi_thuc_hien_id: uuid.UUID,
    ) -> None:
        self._uow.active_session.add(
            LichSuHoKhauORM(
                ho_khau_id=ho_khau_id,
                loai_bien_dong=loai_bien_dong,
                noi_dung=noi_dung,
                nguoi_thuc_hien_id=nguoi_thuc_hien_id,
            )
        )

    def list_history(self, ho_khau_id: int) -> list[HouseholdHistory]:
        rows = self._uow.active_session.scalars(
            select(LichSuHoKhauORM)
            .where(LichSuHoKhauORM.ho_khau_id == ho_khau_id)
            .order_by(LichSuHoKhauORM.thoi_diem.desc(), LichSuHoKhauORM.id.desc())
        )
        return [
            HouseholdHistory(
                id=h.id,
                ho_khau_id=h.ho_khau_id,
                loai_bien_dong=h.loai_bien_dong,
                noi_dung=h.noi_dung,
                nguoi_thuc_hien_id=h.nguoi_thuc_hien_id,
                thoi_diem=h.thoi_diem,
            )
            for h in rows
        ]
