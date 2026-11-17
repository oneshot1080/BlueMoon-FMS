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
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork


class PostgresCanHoRepository(CanHoRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, can_ho_id: int) -> CanHoORM | None:
        return self._uow.active_session.scalar(select(CanHoORM).where(CanHoORM.id == can_ho_id))

    def get_by_code(self, ma_can_ho: str) -> CanHoORM | None:
        return self._uow.active_session.scalar(
            select(CanHoORM).where(CanHoORM.ma_can_ho == ma_can_ho)
        )

    def list_all(self, *, trang_thai: str | None = None, q: str | None = None) -> list[CanHoORM]:
        stmt = select(CanHoORM)
        if trang_thai:
            stmt = stmt.where(CanHoORM.trang_thai == trang_thai)
        if q:
            stmt = stmt.where(CanHoORM.ma_can_ho.ilike(f"%{q.strip()}%"))
        return list(self._uow.active_session.scalars(stmt.order_by(CanHoORM.ma_can_ho)))

    def add(self, can_ho: CanHoORM) -> None:
        self._uow.active_session.add(can_ho)


class PostgresHoKhauRepository(HoKhauRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, ho_khau_id: int) -> HoKhauORM | None:
        return self._uow.active_session.scalar(select(HoKhauORM).where(HoKhauORM.id == ho_khau_id))

    def get_active_by_apartment(self, can_ho_id: int) -> HoKhauORM | None:
        return self._uow.active_session.scalar(
            select(HoKhauORM).where(
                HoKhauORM.can_ho_id == can_ho_id, HoKhauORM.trang_thai == "HIEU_LUC"
            )
        )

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
    ) -> tuple[list[tuple[HoKhauORM, CanHoORM, NhanKhauORM | None]], int]:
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
        return [(r[0], r[1], r[2]) for r in rows], total

    def add(self, ho_khau: HoKhauORM) -> None:
        self._uow.active_session.add(ho_khau)

    def add_history(self, history: LichSuHoKhauORM) -> None:
        self._uow.active_session.add(history)

    def list_history(self, ho_khau_id: int) -> list[LichSuHoKhauORM]:
        return list(
            self._uow.active_session.scalars(
                select(LichSuHoKhauORM)
                .where(LichSuHoKhauORM.ho_khau_id == ho_khau_id)
                .order_by(LichSuHoKhauORM.thoi_diem.desc(), LichSuHoKhauORM.id.desc())
            )
        )

    def flush(self) -> None:
        self._uow.active_session.flush()


class PostgresNhanKhauRepository(NhanKhauRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, nhan_khau_id: int) -> NhanKhauORM | None:
        return self._uow.active_session.scalar(
            select(NhanKhauORM).where(NhanKhauORM.id == nhan_khau_id)
        )

    def exists_active_cccd_hmac(self, cccd_hmac: str, *, exclude_id: int | None = None) -> bool:
        stmt = select(NhanKhauORM.id).where(
            NhanKhauORM.so_cccd_hmac == cccd_hmac,
            NhanKhauORM.trang_thai.in_(("THUONG_TRU", "TAM_TRU")),
        )
        if exclude_id is not None:
            stmt = stmt.where(NhanKhauORM.id != exclude_id)
        return self._uow.active_session.scalar(stmt) is not None

    def list_by_household(self, ho_khau_id: int) -> list[NhanKhauORM]:
        return list(
            self._uow.active_session.scalars(
                select(NhanKhauORM)
                .where(NhanKhauORM.ho_khau_id == ho_khau_id)
                .order_by(NhanKhauORM.id)
            )
        )

    def list_paginated(
        self,
        *,
        q: str | None = None,
        ho_khau_id: int | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[NhanKhauORM, HoKhauORM, CanHoORM]], int]:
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
        return [(r[0], r[1], r[2]) for r in rows], total

    def list_all(self) -> list[NhanKhauORM]:
        return list(self._uow.active_session.scalars(select(NhanKhauORM).order_by(NhanKhauORM.id)))

    def add(self, nhan_khau: NhanKhauORM) -> None:
        self._uow.active_session.add(nhan_khau)


class PostgresTamTruTamVangRepository(TamTruTamVangRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, record_id: int) -> TamTruTamVangORM | None:
        return self._uow.active_session.scalar(
            select(TamTruTamVangORM).where(TamTruTamVangORM.id == record_id)
        )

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
    ) -> tuple[list[tuple[TamTruTamVangORM, CanHoORM, NhanKhauORM | None]], int]:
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
        return [(r[0], r[1], r[2]) for r in rows], total

    def list_active(self) -> list[TamTruTamVangORM]:
        return list(
            self._uow.active_session.scalars(
                select(TamTruTamVangORM).where(TamTruTamVangORM.trang_thai == "HIEU_LUC")
            )
        )

    def add(self, record: TamTruTamVangORM) -> None:
        self._uow.active_session.add(record)
