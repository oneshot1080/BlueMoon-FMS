from abc import ABC, abstractmethod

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
from app.modules.billing.domain.excel_imports import (
    BillingImportError,
    ParsedMeterRow,
    ParsedOpeningDebtRow,
    ParsedVehicleRow,
)
from app.modules.residence.adapters.outbound.models import CanHoORM, HoKhauORM


class KhoanThuRepositoryPort(ABC):
    @abstractmethod
    def get_by_id(self, khoan_thu_id: int) -> KhoanThuORM | None: ...

    @abstractmethod
    def list_all(self, *, is_active: bool | None = None) -> list[KhoanThuORM]: ...

    @abstractmethod
    def list_tiers(self, khoan_thu_id: int) -> list[BangGiaBacThangORM]: ...

    @abstractmethod
    def replace_tiers(self, khoan_thu_id: int, tiers: list[BangGiaBacThangORM]) -> None: ...

    @abstractmethod
    def add(self, khoan_thu: KhoanThuORM) -> None: ...


class DotThuRepositoryPort(ABC):
    @abstractmethod
    def get_by_id(self, dot_thu_id: int) -> DotThuORM | None: ...

    @abstractmethod
    def list_all(self) -> list[DotThuORM]: ...

    @abstractmethod
    def list_dot_items(self, dot_thu_id: int) -> list[tuple[DotThuKhoanThuORM, KhoanThuORM]]: ...

    @abstractmethod
    def add(self, dot_thu: DotThuORM) -> None: ...

    @abstractmethod
    def add_dot_item(self, item: DotThuKhoanThuORM) -> None: ...


class CongNoRepositoryPort(ABC):
    @abstractmethod
    def list_by_household_for_update(
        self, ho_khau_id: int
    ) -> list[tuple[CongNoHoKhauORM, DotThuORM, KhoanThuORM]]: ...

    @abstractmethod
    def list_by_household_readonly(
        self, ho_khau_id: int
    ) -> list[tuple[CongNoHoKhauORM, DotThuORM, KhoanThuORM]]: ...

    @abstractmethod
    def list_by_dot_thu(
        self, dot_thu_id: int
    ) -> list[tuple[CongNoHoKhauORM, HoKhauORM, CanHoORM, KhoanThuORM]]: ...

    @abstractmethod
    def get_by_ids_for_update(
        self, cong_no_ids: list[int]
    ) -> dict[int, tuple[CongNoHoKhauORM, DotThuORM]]: ...

    @abstractmethod
    def add(self, debt: CongNoHoKhauORM) -> None: ...


class PhieuThuRepositoryPort(ABC):
    @abstractmethod
    def get_by_id(self, phieu_thu_id: int) -> PhieuThuORM | None: ...

    @abstractmethod
    def get_by_idempotency_key(self, key: str) -> PhieuThuORM | None: ...

    @abstractmethod
    def list_paginated(
        self,
        *,
        ho_khau_id: int | None = None,
        dot_thu_id: int | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[PhieuThuORM, HoKhauORM, CanHoORM, DotThuORM]], int]: ...

    @abstractmethod
    def list_lines(self, phieu_thu_id: int) -> list[tuple[ChiTietPhieuThuORM, KhoanThuORM]]: ...

    @abstractmethod
    def add(self, phieu_thu: PhieuThuORM) -> None: ...

    @abstractmethod
    def add_line(self, line: ChiTietPhieuThuORM) -> None: ...


class BillingContextQueryPort(ABC):
    @abstractmethod
    def list_active_households(self) -> list[tuple[HoKhauORM, CanHoORM]]: ...

    @abstractmethod
    def get_household_detail(
        self, ho_khau_id: int
    ) -> tuple[HoKhauORM, CanHoORM, str | None] | None: ...

    @abstractmethod
    def list_active_vehicle_counts_by_household(self) -> dict[int, dict[str, int]]: ...

    @abstractmethod
    def list_meter_readings_for_period(
        self, ky_thang: str
    ) -> dict[tuple[int, str], ChiSoDichVuORM]: ...

    @abstractmethod
    def get_collector_name(self, tai_khoan_id: object) -> str | None: ...

    @abstractmethod
    def get_apartment_by_code(self, ma_can_ho: str) -> CanHoORM | None: ...

    @abstractmethod
    def get_active_household_by_apartment(self, can_ho_id: int) -> HoKhauORM | None: ...

    @abstractmethod
    def get_household_by_code(self, ma_ho_khau: str) -> HoKhauORM | None: ...

    @abstractmethod
    def list_vehicles(
        self,
        *,
        ho_khau_id: int | None = None,
        loai_xe: str | None = None,
        trang_thai: str | None = None,
        q: str | None = None,
    ) -> list[tuple[object, HoKhauORM, CanHoORM]]: ...

    @abstractmethod
    def get_vehicle_by_id(self, vehicle_id: int) -> object | None: ...

    @abstractmethod
    def get_active_vehicle_by_plate(self, bien_so: str) -> object | None: ...

    @abstractmethod
    def add_vehicle(self, vehicle: object) -> None: ...

    @abstractmethod
    def list_meter_readings(
        self,
        *,
        ky_thang: str | None = None,
        loai_dich_vu: str | None = None,
        q: str | None = None,
    ) -> list[tuple[ChiSoDichVuORM, CanHoORM]]: ...

    @abstractmethod
    def upsert_meter_reading(
        self,
        *,
        can_ho_id: int,
        ky_thang: str,
        loai_dich_vu: str,
        chi_so_cu: int,
        chi_so_moi: int,
        ghi_chu_goi: str | None,
    ) -> ChiSoDichVuORM: ...

    @abstractmethod
    def flush(self) -> None: ...


class BillingExcelParserPort(ABC):
    @abstractmethod
    def parse_vehicles(
        self, file_bytes: bytes
    ) -> tuple[list[ParsedVehicleRow], list[BillingImportError]]: ...

    @abstractmethod
    def parse_meter_readings(
        self, file_bytes: bytes
    ) -> tuple[list[ParsedMeterRow], list[BillingImportError]]: ...

    @abstractmethod
    def parse_opening_debts(
        self, file_bytes: bytes
    ) -> tuple[list[ParsedOpeningDebtRow], list[BillingImportError]]: ...
