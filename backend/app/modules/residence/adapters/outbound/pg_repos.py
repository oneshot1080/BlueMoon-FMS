"""PostgreSQL repositories for residents and temporary residence/absence records."""

from datetime import date, timedelta

from sqlalchemy import func, or_, select

from app.modules.residence.adapters.outbound.apt_household_repos import (
    PostgresCanHoRepository,
    PostgresHoKhauRepository,
    to_apartment,
    to_household,
    to_resident,
    to_temp_record,
)
from app.modules.residence.adapters.outbound.models import (
    CanHoORM,
    HoKhauORM,
    NhanKhauORM,
    TamTruTamVangORM,
)
from app.modules.residence.application.ports import (
    NhanKhauRepositoryPort,
    TamTruTamVangRepositoryPort,
)
from app.modules.residence.domain.entities import (
    Apartment,
    Household,
    Resident,
    TempResidenceRecord,
)
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork

__all__ = [
    "PostgresCanHoRepository",
    "PostgresHoKhauRepository",
    "PostgresNhanKhauRepository",
    "PostgresTamTruTamVangRepository",
]


class PostgresNhanKhauRepository(NhanKhauRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, nhan_khau_id: int) -> Resident | None:
        row = self._uow.active_session.scalar(
            select(NhanKhauORM).where(NhanKhauORM.id == nhan_khau_id)
        )
        return to_resident(row) if row is not None else None

    def exists_active_cccd_hmac(self, cccd_hmac: str, *, exclude_id: int | None = None) -> bool:
        stmt = select(NhanKhauORM.id).where(
            NhanKhauORM.so_cccd_hmac == cccd_hmac,
            NhanKhauORM.trang_thai.in_(("THUONG_TRU", "TAM_TRU")),
        )
        if exclude_id is not None:
            stmt = stmt.where(NhanKhauORM.id != exclude_id)
        return self._uow.active_session.scalar(stmt) is not None

    def list_by_household(self, ho_khau_id: int) -> list[Resident]:
        rows = self._uow.active_session.scalars(
            select(NhanKhauORM).where(NhanKhauORM.ho_khau_id == ho_khau_id).order_by(NhanKhauORM.id)
        )
        return [to_resident(r) for r in rows]

    def list_paginated(
        self,
        *,
        q: str | None = None,
        ho_khau_id: int | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Resident, Household, Apartment]], int]:
        stmt = (
            select(NhanKhauORM, HoKhauORM, CanHoORM)
            .join(HoKhauORM, NhanKhauORM.ho_khau_id == HoKhauORM.id)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
        )
        if ho_khau_id is not None:
            stmt = stmt.where(NhanKhauORM.ho_khau_id == ho_khau_id)
        if trang_thai:
            stmt = stmt.where(NhanKhauORM.trang_thai == trang_thai)
        if q:
            clean_q = q.strip()
            kw = f"%{clean_q}%"
            stmt = stmt.where(
                or_(
                    NhanKhauORM.ho_ten.ilike(kw),
                    NhanKhauORM.so_cccd_last4 == clean_q,
                    HoKhauORM.ma_ho_khau.ilike(kw),
                    CanHoORM.ma_can_ho.ilike(kw),
                )
            )
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = int(self._uow.active_session.scalar(count_stmt) or 0)
        offset = (page - 1) * page_size
        rows = list(
            self._uow.active_session.execute(
                stmt.order_by(CanHoORM.ma_can_ho, NhanKhauORM.id).offset(offset).limit(page_size)
            ).all()
        )
        return [(to_resident(r[0]), to_household(r[1]), to_apartment(r[2])) for r in rows], total

    def list_all(self) -> list[Resident]:
        rows = self._uow.active_session.scalars(select(NhanKhauORM).order_by(NhanKhauORM.id))
        return [to_resident(r) for r in rows]

    def create(
        self,
        *,
        ho_khau_id: int,
        ho_ten: str,
        ngay_sinh: date,
        gioi_tinh: str,
        so_cccd_enc: str | None,
        so_cccd_hmac: str | None,
        so_cccd_last4: str | None,
        quan_he_chu_ho: str | None,
        email_lien_he: str | None,
        trang_thai: str,
    ) -> Resident:
        row = NhanKhauORM(
            ho_khau_id=ho_khau_id,
            ho_ten=ho_ten,
            ngay_sinh=ngay_sinh,
            gioi_tinh=gioi_tinh,
            so_cccd_enc=so_cccd_enc,
            so_cccd_hmac=so_cccd_hmac,
            so_cccd_last4=so_cccd_last4,
            quan_he_chu_ho=quan_he_chu_ho,
            email_lien_he=email_lien_he,
            trang_thai=trang_thai,
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return to_resident(row)

    def save(self, resident: Resident) -> None:
        row = self._uow.active_session.scalar(
            select(NhanKhauORM).where(NhanKhauORM.id == resident.id)
        )
        if row is None:
            return
        row.ho_khau_id = resident.ho_khau_id
        row.ho_ten = resident.ho_ten
        row.ngay_sinh = resident.ngay_sinh
        row.gioi_tinh = resident.gioi_tinh
        row.so_cccd_enc = resident.so_cccd_enc
        row.so_cccd_hmac = resident.so_cccd_hmac
        row.so_cccd_last4 = resident.so_cccd_last4
        row.quan_he_chu_ho = resident.quan_he_chu_ho
        row.email_lien_he = resident.email_lien_he
        row.trang_thai = resident.trang_thai


class PostgresTamTruTamVangRepository(TamTruTamVangRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, record_id: int) -> TempResidenceRecord | None:
        row = self._uow.active_session.scalar(
            select(TamTruTamVangORM).where(TamTruTamVangORM.id == record_id)
        )
        return to_temp_record(row) if row is not None else None

    def list_paginated(
        self,
        *,
        q: str | None = None,
        loai: str | None = None,
        trang_thai: str | None = None,
        expiring_within_days: int | None = None,
        as_of: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[TempResidenceRecord, Apartment, Resident | None]], int]:
        stmt = (
            select(TamTruTamVangORM, CanHoORM, NhanKhauORM)
            .join(CanHoORM, TamTruTamVangORM.can_ho_id == CanHoORM.id)
            .outerjoin(NhanKhauORM, TamTruTamVangORM.nhan_khau_id == NhanKhauORM.id)
        )
        if loai:
            stmt = stmt.where(TamTruTamVangORM.loai == loai)
        if trang_thai:
            stmt = stmt.where(TamTruTamVangORM.trang_thai == trang_thai)
        if expiring_within_days is not None:
            ref = as_of or date.today()
            deadline = ref + timedelta(days=expiring_within_days)
            stmt = stmt.where(
                TamTruTamVangORM.trang_thai == "HIEU_LUC",
                TamTruTamVangORM.den_ngay >= ref,
                TamTruTamVangORM.den_ngay <= deadline,
            )
        if q:
            clean_q = q.strip()
            kw = f"%{clean_q}%"
            stmt = stmt.where(
                or_(
                    TamTruTamVangORM.ho_ten_khach.ilike(kw),
                    TamTruTamVangORM.so_cccd_khach_last4 == clean_q,
                    CanHoORM.ma_can_ho.ilike(kw),
                )
            )
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = int(self._uow.active_session.scalar(count_stmt) or 0)
        offset = (page - 1) * page_size
        rows = list(
            self._uow.active_session.execute(
                stmt.order_by(TamTruTamVangORM.den_ngay.asc(), TamTruTamVangORM.id.desc())
                .offset(offset)
                .limit(page_size)
            ).all()
        )
        return [
            (to_temp_record(r[0]), to_apartment(r[1]), to_resident(r[2]) if r[2] else None)
            for r in rows
        ], total

    def list_active(self) -> list[TempResidenceRecord]:
        rows = self._uow.active_session.scalars(
            select(TamTruTamVangORM).where(TamTruTamVangORM.trang_thai == "HIEU_LUC")
        )
        return [to_temp_record(r) for r in rows]

    def create(
        self,
        *,
        nhan_khau_id: int | None,
        can_ho_id: int,
        ho_ten_khach: str,
        so_cccd_khach_enc: str | None,
        so_cccd_khach_last4: str | None,
        loai: str,
        tu_ngay: date,
        den_ngay: date,
        ly_do: str | None,
        trang_thai: str,
    ) -> TempResidenceRecord:
        row = TamTruTamVangORM(
            nhan_khau_id=nhan_khau_id,
            can_ho_id=can_ho_id,
            ho_ten_khach=ho_ten_khach,
            so_cccd_khach_enc=so_cccd_khach_enc,
            so_cccd_khach_last4=so_cccd_khach_last4,
            loai=loai,
            tu_ngay=tu_ngay,
            den_ngay=den_ngay,
            ly_do=ly_do,
            trang_thai=trang_thai,
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return to_temp_record(row)

    def save(self, record: TempResidenceRecord) -> None:
        row = self._uow.active_session.scalar(
            select(TamTruTamVangORM).where(TamTruTamVangORM.id == record.id)
        )
        if row is None:
            return
        row.den_ngay = record.den_ngay
        row.ly_do = record.ly_do
        row.trang_thai = record.trang_thai
