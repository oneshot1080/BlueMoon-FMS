from collections import defaultdict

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
    BillingContextQueryPort,
    CongNoRepositoryPort,
    DotThuRepositoryPort,
    KhoanThuRepositoryPort,
    PhieuThuRepositoryPort,
)
from app.modules.identity.adapters.outbound.models import TaiKhoanORM
from app.modules.residence.adapters.outbound.models import (
    CanHoORM,
    HoKhauORM,
    NhanKhauORM,
    PhuongTienORM,
)
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork


class PostgresKhoanThuRepository(KhoanThuRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, khoan_thu_id: int) -> KhoanThuORM | None:
        return self._uow.active_session.scalar(
            select(KhoanThuORM).where(KhoanThuORM.id == khoan_thu_id)
        )

    def list_all(self, *, is_active: bool | None = None) -> list[KhoanThuORM]:
        stmt = select(KhoanThuORM)
        if is_active is not None:
            stmt = stmt.where(KhoanThuORM.is_active == is_active)
        return list(self._uow.active_session.scalars(stmt.order_by(KhoanThuORM.id)))

    def list_tiers(self, khoan_thu_id: int) -> list[BangGiaBacThangORM]:
        return list(
            self._uow.active_session.scalars(
                select(BangGiaBacThangORM)
                .where(BangGiaBacThangORM.khoan_thu_id == khoan_thu_id)
                .order_by(BangGiaBacThangORM.bac_tu, BangGiaBacThangORM.id)
            )
        )

    def replace_tiers(self, khoan_thu_id: int, tiers: list[BangGiaBacThangORM]) -> None:
        self._uow.active_session.execute(
            delete(BangGiaBacThangORM).where(BangGiaBacThangORM.khoan_thu_id == khoan_thu_id)
        )
        for tier in tiers:
            self._uow.active_session.add(tier)

    def add(self, khoan_thu: KhoanThuORM) -> None:
        self._uow.active_session.add(khoan_thu)


class PostgresDotThuRepository(DotThuRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, dot_thu_id: int) -> DotThuORM | None:
        return self._uow.active_session.scalar(select(DotThuORM).where(DotThuORM.id == dot_thu_id))

    def list_all(self) -> list[DotThuORM]:
        return list(
            self._uow.active_session.scalars(
                select(DotThuORM).order_by(DotThuORM.ngay_bat_dau.desc(), DotThuORM.id.desc())
            )
        )

    def list_dot_items(self, dot_thu_id: int) -> list[tuple[DotThuKhoanThuORM, KhoanThuORM]]:
        stmt = (
            select(DotThuKhoanThuORM, KhoanThuORM)
            .join(KhoanThuORM, DotThuKhoanThuORM.khoan_thu_id == KhoanThuORM.id)
            .where(DotThuKhoanThuORM.dot_thu_id == dot_thu_id)
            .order_by(KhoanThuORM.id)
        )
        return [(r[0], r[1]) for r in self._uow.active_session.execute(stmt).all()]

    def add(self, dot_thu: DotThuORM) -> None:
        self._uow.active_session.add(dot_thu)

    def add_dot_item(self, item: DotThuKhoanThuORM) -> None:
        self._uow.active_session.add(item)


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
    ) -> list[tuple[CongNoHoKhauORM, DotThuORM, KhoanThuORM]]:
        stmt = self._base_household_stmt(ho_khau_id).with_for_update(of=CongNoHoKhauORM)
        return [(r[0], r[1], r[2]) for r in self._uow.active_session.execute(stmt).all()]

    def list_by_household_readonly(
        self, ho_khau_id: int
    ) -> list[tuple[CongNoHoKhauORM, DotThuORM, KhoanThuORM]]:
        stmt = self._base_household_stmt(ho_khau_id)
        return [(r[0], r[1], r[2]) for r in self._uow.active_session.execute(stmt).all()]

    def list_by_dot_thu(
        self, dot_thu_id: int
    ) -> list[tuple[CongNoHoKhauORM, HoKhauORM, CanHoORM, KhoanThuORM]]:
        stmt = (
            select(CongNoHoKhauORM, HoKhauORM, CanHoORM, KhoanThuORM)
            .join(HoKhauORM, CongNoHoKhauORM.ho_khau_id == HoKhauORM.id)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
            .join(KhoanThuORM, CongNoHoKhauORM.khoan_thu_id == KhoanThuORM.id)
            .where(CongNoHoKhauORM.dot_thu_id == dot_thu_id)
            .order_by(CanHoORM.ma_can_ho.asc(), KhoanThuORM.id.asc())
        )
        return [(r[0], r[1], r[2], r[3]) for r in self._uow.active_session.execute(stmt).all()]

    def get_by_ids_for_update(
        self, cong_no_ids: list[int]
    ) -> dict[int, tuple[CongNoHoKhauORM, DotThuORM]]:
        if not cong_no_ids:
            return {}
        stmt = (
            select(CongNoHoKhauORM, DotThuORM)
            .join(DotThuORM, CongNoHoKhauORM.dot_thu_id == DotThuORM.id)
            .where(CongNoHoKhauORM.id.in_(cong_no_ids))
            .with_for_update(of=CongNoHoKhauORM)
        )
        return {r[0].id: (r[0], r[1]) for r in self._uow.active_session.execute(stmt).all()}

    def add(self, debt: CongNoHoKhauORM) -> None:
        self._uow.active_session.add(debt)


class PostgresPhieuThuRepository(PhieuThuRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, phieu_thu_id: int) -> PhieuThuORM | None:
        return self._uow.active_session.scalar(
            select(PhieuThuORM).where(PhieuThuORM.id == phieu_thu_id)
        )

    def get_by_idempotency_key(self, key: str) -> PhieuThuORM | None:
        return self._uow.active_session.scalar(
            select(PhieuThuORM).where(PhieuThuORM.idempotency_key == key)
        )

    def list_paginated(
        self,
        *,
        ho_khau_id: int | None = None,
        dot_thu_id: int | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[PhieuThuORM, HoKhauORM, CanHoORM, DotThuORM]], int]:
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
        return [(r[0], r[1], r[2], r[3]) for r in rows], total

    def list_lines(self, phieu_thu_id: int) -> list[tuple[ChiTietPhieuThuORM, KhoanThuORM]]:
        stmt = (
            select(ChiTietPhieuThuORM, KhoanThuORM)
            .join(KhoanThuORM, ChiTietPhieuThuORM.khoan_thu_id == KhoanThuORM.id)
            .where(ChiTietPhieuThuORM.phieu_thu_id == phieu_thu_id)
            .order_by(ChiTietPhieuThuORM.id.asc())
        )
        return [(r[0], r[1]) for r in self._uow.active_session.execute(stmt).all()]

    def add(self, phieu_thu: PhieuThuORM) -> None:
        self._uow.active_session.add(phieu_thu)

    def add_line(self, line: ChiTietPhieuThuORM) -> None:
        self._uow.active_session.add(line)


class PostgresBillingContextQuery(BillingContextQueryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def list_active_households(self) -> list[tuple[HoKhauORM, CanHoORM]]:
        stmt = (
            select(HoKhauORM, CanHoORM)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
            .where(HoKhauORM.trang_thai == "HIEU_LUC")
            .order_by(CanHoORM.ma_can_ho.asc())
        )
        return [(r[0], r[1]) for r in self._uow.active_session.execute(stmt).all()]

    def get_household_detail(
        self, ho_khau_id: int
    ) -> tuple[HoKhauORM, CanHoORM, str | None] | None:
        row = self._uow.active_session.execute(
            select(HoKhauORM, CanHoORM, NhanKhauORM.ho_ten)
            .join(CanHoORM, HoKhauORM.can_ho_id == CanHoORM.id)
            .outerjoin(NhanKhauORM, HoKhauORM.chu_ho_id == NhanKhauORM.id)
            .where(HoKhauORM.id == ho_khau_id)
        ).first()
        if row is None:
            return None
        return row[0], row[1], row[2]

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

    def list_meter_readings_for_period(
        self, ky_thang: str
    ) -> dict[tuple[int, str], ChiSoDichVuORM]:
        rows = self._uow.active_session.scalars(
            select(ChiSoDichVuORM).where(ChiSoDichVuORM.ky_thang == ky_thang)
        )
        return {(r.can_ho_id, r.loai_dich_vu): r for r in rows}

    def get_collector_name(self, tai_khoan_id: object) -> str | None:
        return self._uow.active_session.scalar(
            select(TaiKhoanORM.ho_ten).where(TaiKhoanORM.id == tai_khoan_id)
        )

    def get_apartment_by_code(self, ma_can_ho: str) -> CanHoORM | None:
        return self._uow.active_session.scalar(
            select(CanHoORM).where(CanHoORM.ma_can_ho == ma_can_ho.strip().upper())
        )

    def get_active_household_by_apartment(self, can_ho_id: int) -> HoKhauORM | None:
        return self._uow.active_session.scalar(
            select(HoKhauORM).where(
                HoKhauORM.can_ho_id == can_ho_id, HoKhauORM.trang_thai == "HIEU_LUC"
            )
        )

    def get_household_by_code(self, ma_ho_khau: str) -> HoKhauORM | None:
        return self._uow.active_session.scalar(
            select(HoKhauORM).where(HoKhauORM.ma_ho_khau == ma_ho_khau.strip().upper())
        )

    def list_vehicles(
        self,
        *,
        ho_khau_id: int | None = None,
        loai_xe: str | None = None,
        trang_thai: str | None = None,
        q: str | None = None,
    ) -> list[tuple[object, HoKhauORM, CanHoORM]]:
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
            (r[0], r[1], r[2])
            for r in self._uow.active_session.execute(
                stmt.order_by(CanHoORM.ma_can_ho, PhuongTienORM.id.desc())
            ).all()
        ]

    def get_vehicle_by_id(self, vehicle_id: int) -> PhuongTienORM | None:
        return self._uow.active_session.scalar(
            select(PhuongTienORM).where(PhuongTienORM.id == vehicle_id)
        )

    def get_active_vehicle_by_plate(self, bien_so: str) -> PhuongTienORM | None:
        return self._uow.active_session.scalar(
            select(PhuongTienORM).where(
                PhuongTienORM.bien_so == bien_so.strip().upper(),
                PhuongTienORM.trang_thai == "DANG_GUI",
            )
        )

    def add_vehicle(self, vehicle: object) -> None:
        self._uow.active_session.add(vehicle)

    def list_meter_readings(
        self,
        *,
        ky_thang: str | None = None,
        loai_dich_vu: str | None = None,
        q: str | None = None,
    ) -> list[tuple[ChiSoDichVuORM, CanHoORM]]:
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
            (r[0], r[1])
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
    ) -> ChiSoDichVuORM:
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
            return existing
        row = ChiSoDichVuORM(
            can_ho_id=can_ho_id,
            ky_thang=ky_thang,
            loai_dich_vu=loai_dich_vu,
            chi_so_cu=chi_so_cu,
            chi_so_moi=chi_so_moi,
            ghi_chu_goi=ghi_chu_goi,
        )
        self._uow.active_session.add(row)
        return row

    def flush(self) -> None:
        self._uow.active_session.flush()
