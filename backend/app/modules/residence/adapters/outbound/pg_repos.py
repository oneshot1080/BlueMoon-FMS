import uuid
from datetime import date, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased

from app.modules.residence.adapters.outbound.models import (
    CanHoORM,
    HoKhauORM,
    LichSuHoKhauORM,
    NhanKhauORM,
    TamTruTamVangORM,
)
from app.modules.residence.application.ports import (
    CanHoRepositoryPort,
    HoKhauRepositoryPort,
    NhanKhauRepositoryPort,
    TamTruTamVangRepositoryPort,
)
from app.modules.residence.domain.entities import (
    Apartment,
    Household,
    HouseholdHistory,
    Resident,
    TempResidenceRecord,
)
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork


def _to_apartment(row: CanHoORM) -> Apartment:
    return Apartment(
        id=row.id,
        ma_can_ho=row.ma_can_ho,
        tang=row.tang,
        dien_tich_m2=float(row.dien_tich_m2),
        trang_thai=row.trang_thai,
    )


def _to_household(row: HoKhauORM) -> Household:
    return Household(
        id=row.id,
        ma_ho_khau=row.ma_ho_khau,
        can_ho_id=row.can_ho_id,
        chu_ho_id=row.chu_ho_id,
        ngay_lap=row.ngay_lap,
        trang_thai=row.trang_thai,
        ghi_chu=row.ghi_chu,
    )


def _to_resident(row: NhanKhauORM) -> Resident:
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


def _to_temp(row: TamTruTamVangORM) -> TempResidenceRecord:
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
        return _to_apartment(row) if row is not None else None

    def get_by_code(self, ma_can_ho: str) -> Apartment | None:
        row = self._uow.active_session.scalar(
            select(CanHoORM).where(CanHoORM.ma_can_ho == ma_can_ho)
        )
        return _to_apartment(row) if row is not None else None

    def list_all(self, *, trang_thai: str | None = None, q: str | None = None) -> list[Apartment]:
        stmt = select(CanHoORM)
        if trang_thai:
            stmt = stmt.where(CanHoORM.trang_thai == trang_thai)
        if q:
            stmt = stmt.where(CanHoORM.ma_can_ho.ilike(f"%{q.strip()}%"))
        rows = self._uow.active_session.scalars(stmt.order_by(CanHoORM.ma_can_ho))
        return [_to_apartment(row) for row in rows]

    def create(
        self, *, ma_can_ho: str, tang: int, dien_tich_m2: float, trang_thai: str
    ) -> Apartment:
        row = CanHoORM(
            ma_can_ho=ma_can_ho, tang=tang, dien_tich_m2=dien_tich_m2, trang_thai=trang_thai
        )
        self._uow.active_session.add(row)
        self._uow.active_session.flush()
        return _to_apartment(row)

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
        return _to_household(row) if row is not None else None

    def get_active_by_apartment(self, can_ho_id: int) -> Household | None:
        row = self._uow.active_session.scalar(
            select(HoKhauORM).where(
                HoKhauORM.can_ho_id == can_ho_id, HoKhauORM.trang_thai == "HIEU_LUC"
            )
        )
        return _to_household(row) if row is not None else None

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
            (_to_household(r[0]), _to_apartment(r[1]), _to_resident(r[2]) if r[2] else None)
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
        return _to_household(row)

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


class PostgresNhanKhauRepository(NhanKhauRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, nhan_khau_id: int) -> Resident | None:
        row = self._uow.active_session.scalar(
            select(NhanKhauORM).where(NhanKhauORM.id == nhan_khau_id)
        )
        return _to_resident(row) if row is not None else None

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
        return [_to_resident(r) for r in rows]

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
        return [(_to_resident(r[0]), _to_household(r[1]), _to_apartment(r[2])) for r in rows], total

    def list_all(self) -> list[Resident]:
        rows = self._uow.active_session.scalars(select(NhanKhauORM).order_by(NhanKhauORM.id))
        return [_to_resident(r) for r in rows]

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
        return _to_resident(row)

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
        return _to_temp(row) if row is not None else None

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
            (_to_temp(r[0]), _to_apartment(r[1]), _to_resident(r[2]) if r[2] else None)
            for r in rows
        ], total

    def list_active(self) -> list[TempResidenceRecord]:
        rows = self._uow.active_session.scalars(
            select(TamTruTamVangORM).where(TamTruTamVangORM.trang_thai == "HIEU_LUC")
        )
        return [_to_temp(r) for r in rows]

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
        return _to_temp(row)

    def save(self, record: TempResidenceRecord) -> None:
        row = self._uow.active_session.scalar(
            select(TamTruTamVangORM).where(TamTruTamVangORM.id == record.id)
        )
        if row is None:
            return
        row.den_ngay = record.den_ngay
        row.ly_do = record.ly_do
        row.trang_thai = record.trang_thai
