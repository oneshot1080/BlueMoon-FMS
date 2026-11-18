"""Outbound repository, context query, and Excel parser ports for billing."""

import uuid
from datetime import date
from typing import Protocol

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
from app.modules.billing.domain.excel_imports import (
    BillingImportError,
    ParsedMeterRow,
    ParsedOpeningDebtRow,
    ParsedVehicleRow,
)


class KhoanThuRepositoryPort(Protocol):
    def get_by_id(self, khoan_thu_id: int) -> FeeType | None: ...

    def list_all(self, *, is_active: bool | None = None) -> list[FeeType]: ...

    def list_tiers(self, khoan_thu_id: int) -> list[PriceTierRecord]: ...

    def replace_tiers(
        self, khoan_thu_id: int, tiers: list[PriceTierRecord]
    ) -> list[PriceTierRecord]: ...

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
    ) -> FeeType: ...

    def save(self, fee: FeeType) -> FeeType: ...


class DotThuRepositoryPort(Protocol):
    def get_by_id(self, dot_thu_id: int) -> BillingPeriod | None: ...

    def list_all(self) -> list[BillingPeriod]: ...

    def list_dot_items(self, dot_thu_id: int) -> list[tuple[PeriodFeeSnapshot, FeeType]]: ...

    def create(
        self,
        *,
        ten_dot: str,
        ky_thang: str | None,
        ngay_bat_dau: date,
        han_nop: date,
        trang_thai: str = "DANG_THU",
    ) -> BillingPeriod: ...

    def save(self, dot_thu: BillingPeriod) -> BillingPeriod: ...

    def add_dot_item(
        self,
        *,
        dot_thu_id: int,
        khoan_thu_id: int,
        don_gia_ap_dung: int,
        bang_gia_snapshot: list[dict[str, object]] | dict[str, object] | None = None,
    ) -> PeriodFeeSnapshot: ...


class CongNoRepositoryPort(Protocol):
    def list_by_household_for_update(
        self, ho_khau_id: int
    ) -> list[tuple[HouseholdDebt, BillingPeriod, FeeType]]: ...

    def list_by_household_readonly(
        self, ho_khau_id: int
    ) -> list[tuple[HouseholdDebt, BillingPeriod, FeeType]]: ...

    def list_by_dot_thu(
        self, dot_thu_id: int
    ) -> list[tuple[HouseholdDebt, HouseholdRef, ApartmentRef, FeeType]]: ...

    def get_by_ids_for_update(
        self, cong_no_ids: list[int]
    ) -> dict[int, tuple[HouseholdDebt, BillingPeriod]]: ...

    def create(
        self,
        *,
        dot_thu_id: int,
        ho_khau_id: int,
        khoan_thu_id: int,
        so_tien_phai_nop: int,
        so_tien_da_nop: int = 0,
        trang_thai: str = "CHUA_NOP",
    ) -> HouseholdDebt: ...

    def update_payment(
        self, *, cong_no_id: int, so_tien_da_nop: int, trang_thai: str
    ) -> HouseholdDebt: ...


class PhieuThuRepositoryPort(Protocol):
    def get_by_id(self, phieu_thu_id: int) -> Receipt | None: ...

    def get_by_idempotency_key(self, key: str) -> Receipt | None: ...

    def list_paginated(
        self,
        *,
        ho_khau_id: int | None = None,
        dot_thu_id: int | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Receipt, HouseholdRef, ApartmentRef, BillingPeriod]], int]: ...

    def list_lines(self, phieu_thu_id: int) -> list[tuple[ReceiptLine, FeeType]]: ...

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
    ) -> Receipt: ...

    def save(self, phieu_thu: Receipt) -> Receipt: ...

    def create_line(
        self,
        *,
        phieu_thu_id: int,
        cong_no_id: int | None,
        khoan_thu_id: int,
        so_tien_phan_bo: int,
    ) -> ReceiptLine: ...


class HouseholdContextQueryPort(Protocol):
    """Read-only queries across residence and identity needed by billing use cases."""

    def list_active_households(self) -> list[tuple[HouseholdRef, ApartmentRef]]: ...

    def get_household_detail(
        self, ho_khau_id: int
    ) -> tuple[HouseholdRef, ApartmentRef, str | None] | None: ...

    def get_collector_name(self, tai_khoan_id: uuid.UUID) -> str | None: ...

    def get_apartment_by_code(self, ma_can_ho: str) -> ApartmentRef | None: ...

    def get_active_household_by_apartment(self, can_ho_id: int) -> HouseholdRef | None: ...

    def get_household_by_code(self, ma_ho_khau: str) -> HouseholdRef | None: ...


class VehicleRepositoryPort(Protocol):
    """Vehicle parking queries and mutations used by fee calculation and registration."""

    def list_active_vehicle_counts_by_household(self) -> dict[int, dict[str, int]]: ...

    def list_vehicles(
        self,
        *,
        ho_khau_id: int | None = None,
        loai_xe: str | None = None,
        trang_thai: str | None = None,
        q: str | None = None,
    ) -> list[tuple[Vehicle, HouseholdRef, ApartmentRef]]: ...

    def get_vehicle_by_id(self, vehicle_id: int) -> Vehicle | None: ...

    def get_active_vehicle_by_plate(self, bien_so: str) -> Vehicle | None: ...

    def create_vehicle(
        self,
        *,
        ho_khau_id: int,
        loai_xe: str,
        bien_so: str,
        ngay_bat_dau: date,
        trang_thai: str = "DANG_GUI",
    ) -> Vehicle: ...

    def save_vehicle(self, vehicle: Vehicle) -> Vehicle: ...


class MeterReadingRepositoryPort(Protocol):
    """Utility meter reading queries and upserts."""

    def list_meter_readings_for_period(
        self, ky_thang: str
    ) -> dict[tuple[int, str], MeterReading]: ...

    def list_meter_readings(
        self,
        *,
        ky_thang: str | None = None,
        loai_dich_vu: str | None = None,
        q: str | None = None,
    ) -> list[tuple[MeterReading, ApartmentRef]]: ...

    def upsert_meter_reading(
        self,
        *,
        can_ho_id: int,
        ky_thang: str,
        loai_dich_vu: str,
        chi_so_cu: int,
        chi_so_moi: int,
        ghi_chu_goi: str | None,
    ) -> MeterReading: ...


class BillingExcelParserPort(Protocol):
    def parse_vehicles(
        self, file_bytes: bytes
    ) -> tuple[list[ParsedVehicleRow], list[BillingImportError]]: ...

    def parse_meter_readings(
        self, file_bytes: bytes
    ) -> tuple[list[ParsedMeterRow], list[BillingImportError]]: ...

    def parse_opening_debts(
        self, file_bytes: bytes
    ) -> tuple[list[ParsedOpeningDebtRow], list[BillingImportError]]: ...

    def build_meter_template(
        self,
        *,
        include_samples: bool = True,
        sample_apartment_code: str = "A-1205",
        sample_period_hint: str = "2026-11",
    ) -> bytes: ...
