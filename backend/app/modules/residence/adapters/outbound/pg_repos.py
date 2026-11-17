from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased

from app.modules.residence.adapters.outbound.models import (
    CanHoORM,
    HoKhauORM,
    LichSuHoKhauORM,
    NhanKhauORM,
)
from app.modules.residence.application.ports import (
    CanHoRepositoryPort,
    HoKhauRepositoryPort,
    NhanKhauRepositoryPort,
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

    def exists_active_cccd_hmac(self, cccd_hmac: str) -> bool:
        found = self._uow.active_session.scalar(
            select(NhanKhauORM.id).where(
                NhanKhauORM.so_cccd_hmac == cccd_hmac,
                NhanKhauORM.trang_thai.in_(("THUONG_TRU", "TAM_TRU")),
            )
        )
        return found is not None

    def list_by_household(self, ho_khau_id: int) -> list[NhanKhauORM]:
        return list(
            self._uow.active_session.scalars(
                select(NhanKhauORM)
                .where(NhanKhauORM.ho_khau_id == ho_khau_id)
                .order_by(NhanKhauORM.id)
            )
        )

    def add(self, nhan_khau: NhanKhauORM) -> None:
        self._uow.active_session.add(nhan_khau)
