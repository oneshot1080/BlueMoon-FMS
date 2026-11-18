import uuid
from abc import ABC, abstractmethod
from datetime import date

from app.modules.residence.domain.entities import (
    Apartment,
    Household,
    HouseholdHistory,
    Resident,
    TempResidenceRecord,
)
from app.modules.residence.domain.excel_migration import ImportRowError, ParsedResidenceRow


class CanHoRepositoryPort(ABC):
    @abstractmethod
    def get_by_id(self, can_ho_id: int) -> Apartment | None: ...

    @abstractmethod
    def get_by_code(self, ma_can_ho: str) -> Apartment | None: ...

    @abstractmethod
    def list_all(
        self, *, trang_thai: str | None = None, q: str | None = None
    ) -> list[Apartment]: ...

    @abstractmethod
    def create(
        self, *, ma_can_ho: str, tang: int, dien_tich_m2: float, trang_thai: str
    ) -> Apartment: ...

    @abstractmethod
    def save(self, apartment: Apartment) -> None: ...


class HoKhauRepositoryPort(ABC):
    @abstractmethod
    def get_by_id(self, ho_khau_id: int) -> Household | None: ...

    @abstractmethod
    def get_active_by_apartment(self, can_ho_id: int) -> Household | None: ...

    @abstractmethod
    def count_by_apartment(self, can_ho_id: int) -> int: ...

    @abstractmethod
    def count_active(self) -> int: ...

    @abstractmethod
    def list_paginated(
        self,
        *,
        q: str | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Household, Apartment, Resident | None]], int]: ...

    @abstractmethod
    def create(
        self,
        *,
        ma_ho_khau: str,
        can_ho_id: int,
        chu_ho_id: int | None,
        ngay_lap: date,
        trang_thai: str,
        ghi_chu: str | None,
    ) -> Household: ...

    @abstractmethod
    def save(self, household: Household) -> None: ...

    @abstractmethod
    def add_history(
        self,
        *,
        ho_khau_id: int,
        loai_bien_dong: str,
        noi_dung: str,
        nguoi_thuc_hien_id: uuid.UUID,
    ) -> None: ...

    @abstractmethod
    def list_history(self, ho_khau_id: int) -> list[HouseholdHistory]: ...


class NhanKhauRepositoryPort(ABC):
    @abstractmethod
    def get_by_id(self, nhan_khau_id: int) -> Resident | None: ...

    @abstractmethod
    def exists_active_cccd_hmac(self, cccd_hmac: str, *, exclude_id: int | None = None) -> bool: ...

    @abstractmethod
    def list_by_household(self, ho_khau_id: int) -> list[Resident]: ...

    @abstractmethod
    def list_paginated(
        self,
        *,
        q: str | None = None,
        ho_khau_id: int | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Resident, Household, Apartment]], int]: ...

    @abstractmethod
    def list_all(self) -> list[Resident]: ...

    @abstractmethod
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
    ) -> Resident: ...

    @abstractmethod
    def save(self, resident: Resident) -> None: ...


class TamTruTamVangRepositoryPort(ABC):
    @abstractmethod
    def get_by_id(self, record_id: int) -> TempResidenceRecord | None: ...

    @abstractmethod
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
    ) -> tuple[list[tuple[TempResidenceRecord, Apartment, Resident | None]], int]: ...

    @abstractmethod
    def list_active(self) -> list[TempResidenceRecord]: ...

    @abstractmethod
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
    ) -> TempResidenceRecord: ...

    @abstractmethod
    def save(self, record: TempResidenceRecord) -> None: ...


class ResidenceExcelParserPort(ABC):
    @abstractmethod
    def parse_residence(
        self, file_bytes: bytes
    ) -> tuple[list[ParsedResidenceRow], list[ImportRowError]]: ...

    @abstractmethod
    def build_migration_template(
        self,
        kind: str,
        *,
        include_samples: bool = True,
        sample_apartment_code: str | None = None,
    ) -> bytes: ...
