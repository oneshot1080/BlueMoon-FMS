from abc import ABC, abstractmethod
from datetime import date

from app.modules.residence.adapters.outbound.models import (
    CanHoORM,
    HoKhauORM,
    LichSuHoKhauORM,
    NhanKhauORM,
    TamTruTamVangORM,
)
from app.modules.residence.domain.excel_migration import ImportRowError, ParsedResidenceRow


class CanHoRepositoryPort(ABC):
    @abstractmethod
    def get_by_id(self, can_ho_id: int) -> CanHoORM | None: ...

    @abstractmethod
    def get_by_code(self, ma_can_ho: str) -> CanHoORM | None: ...

    @abstractmethod
    def list_all(
        self, *, trang_thai: str | None = None, q: str | None = None
    ) -> list[CanHoORM]: ...

    @abstractmethod
    def add(self, can_ho: CanHoORM) -> None: ...


class HoKhauRepositoryPort(ABC):
    @abstractmethod
    def get_by_id(self, ho_khau_id: int) -> HoKhauORM | None: ...

    @abstractmethod
    def get_active_by_apartment(self, can_ho_id: int) -> HoKhauORM | None: ...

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
    ) -> tuple[list[tuple[HoKhauORM, CanHoORM, NhanKhauORM | None]], int]: ...

    @abstractmethod
    def add(self, ho_khau: HoKhauORM) -> None: ...

    @abstractmethod
    def add_history(self, history: LichSuHoKhauORM) -> None: ...

    @abstractmethod
    def list_history(self, ho_khau_id: int) -> list[LichSuHoKhauORM]: ...

    @abstractmethod
    def flush(self) -> None: ...


class NhanKhauRepositoryPort(ABC):
    @abstractmethod
    def get_by_id(self, nhan_khau_id: int) -> NhanKhauORM | None: ...

    @abstractmethod
    def exists_active_cccd_hmac(self, cccd_hmac: str, *, exclude_id: int | None = None) -> bool: ...

    @abstractmethod
    def list_by_household(self, ho_khau_id: int) -> list[NhanKhauORM]: ...

    @abstractmethod
    def list_paginated(
        self,
        *,
        q: str | None = None,
        ho_khau_id: int | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[NhanKhauORM, HoKhauORM, CanHoORM]], int]: ...

    @abstractmethod
    def list_all(self) -> list[NhanKhauORM]: ...

    @abstractmethod
    def add(self, nhan_khau: NhanKhauORM) -> None: ...


class TamTruTamVangRepositoryPort(ABC):
    @abstractmethod
    def get_by_id(self, record_id: int) -> TamTruTamVangORM | None: ...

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
    ) -> tuple[list[tuple[TamTruTamVangORM, CanHoORM, NhanKhauORM | None]], int]: ...

    @abstractmethod
    def list_active(self) -> list[TamTruTamVangORM]: ...

    @abstractmethod
    def add(self, record: TamTruTamVangORM) -> None: ...


class ResidenceExcelParserPort(ABC):
    @abstractmethod
    def parse_residence(
        self, file_bytes: bytes
    ) -> tuple[list[ParsedResidenceRow], list[ImportRowError]]: ...
