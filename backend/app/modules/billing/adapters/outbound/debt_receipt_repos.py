"""PostgreSQL repositories for household debts and payment receipts."""

import uuid

from sqlalchemy import func, select

from app.modules.billing.adapters.outbound.context_repos import to_apartment_ref, to_household_ref
from app.modules.billing.adapters.outbound.mappers import (
    to_debt,
    to_fee,
    to_period,
    to_receipt,
    to_receipt_line,
)
from app.modules.billing.adapters.outbound.models import (
    ChiTietPhieuThuORM,
    CongNoHoKhauORM,
    DotThuORM,
    KhoanThuORM,
    PhieuThuORM,
)
from app.modules.billing.application.ports import CongNoRepositoryPort, PhieuThuRepositoryPort
from app.modules.billing.domain.entities import (
    ApartmentRef,
    BillingPeriod,
    FeeType,
    HouseholdDebt,
    HouseholdRef,
    Receipt,
    ReceiptLine,
)
from app.modules.residence.adapters.outbound.models import CanHoORM, HoKhauORM
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork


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
            (to_debt(r[0]), to_period(r[1]), to_fee(r[2]))
            for r in self._uow.active_session.execute(stmt).all()
        ]

    def list_by_household_readonly(
        self, ho_khau_id: int
    ) -> list[tuple[HouseholdDebt, BillingPeriod, FeeType]]:
        stmt = self._base_household_stmt(ho_khau_id)
        return [
            (to_debt(r[0]), to_period(r[1]), to_fee(r[2]))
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
            (to_debt(r[0]), to_household_ref(r[1]), to_apartment_ref(r[2]), to_fee(r[3]))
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
            r[0].id: (to_debt(r[0]), to_period(r[1]))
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
        return to_debt(row)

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
        return to_debt(row)


class PostgresPhieuThuRepository(PhieuThuRepositoryPort):
    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def get_by_id(self, phieu_thu_id: int) -> Receipt | None:
        row = self._uow.active_session.scalar(
            select(PhieuThuORM).where(PhieuThuORM.id == phieu_thu_id)
        )
        return to_receipt(row) if row is not None else None

    def get_by_idempotency_key(self, key: str) -> Receipt | None:
        row = self._uow.active_session.scalar(
            select(PhieuThuORM).where(PhieuThuORM.idempotency_key == key)
        )
        return to_receipt(row) if row is not None else None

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
            (to_receipt(r[0]), to_household_ref(r[1]), to_apartment_ref(r[2]), to_period(r[3]))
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
            (to_receipt_line(r[0]), to_fee(r[1]))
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
        return to_receipt(row)

    def save(self, phieu_thu: Receipt) -> Receipt:
        row = self._uow.active_session.scalar(
            select(PhieuThuORM).where(PhieuThuORM.id == phieu_thu.id)
        )
        if row is not None:
            row.ma_phieu_thu = phieu_thu.ma_phieu_thu
            row.trang_thai = phieu_thu.trang_thai
            row.ly_do_huy = phieu_thu.ly_do_huy
            self._uow.active_session.flush()
            return to_receipt(row)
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
        return to_receipt_line(row)
