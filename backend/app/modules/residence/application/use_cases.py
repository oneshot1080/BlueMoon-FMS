import uuid
from datetime import date
from decimal import Decimal

from app.modules.residence.application.apartments_households import ApartmentHouseholdService
from app.modules.residence.application.ports import (
    CanHoRepositoryPort,
    HoKhauRepositoryPort,
    NhanKhauRepositoryPort,
    ResidenceExcelParserPort,
    TamTruTamVangRepositoryPort,
)
from app.modules.residence.application.residents import ResidentService
from app.modules.residence.application.temp_residence import TempResidenceService
from app.modules.residence.domain.entities import (
    Apartment,
    Household,
    HouseholdHistory,
    Resident,
    TempResidenceRecord,
)
from app.shared.application.ports import AuditPort, CccdCryptoPort, UnitOfWorkPort


class ResidenceUseCases:
    """Facade coordinating focused residence application services."""

    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        can_ho_repo: CanHoRepositoryPort,
        ho_khau_repo: HoKhauRepositoryPort,
        nhan_khau_repo: NhanKhauRepositoryPort,
        tam_tru_repo: TamTruTamVangRepositoryPort | None = None,
        crypto: CccdCryptoPort,
        audit: AuditPort,
        excel_parser: ResidenceExcelParserPort | None = None,
    ) -> None:
        self.apartments = ApartmentHouseholdService(
            uow=uow,
            can_ho_repo=can_ho_repo,
            ho_khau_repo=ho_khau_repo,
            nhan_khau_repo=nhan_khau_repo,
            crypto=crypto,
            audit=audit,
        )
        self.residents = ResidentService(
            uow=uow,
            can_ho_repo=can_ho_repo,
            ho_khau_repo=ho_khau_repo,
            nhan_khau_repo=nhan_khau_repo,
            crypto=crypto,
            audit=audit,
            excel_parser=excel_parser,
        )
        self._excel = excel_parser
        self.temp_records = TempResidenceService(
            uow=uow,
            can_ho_repo=can_ho_repo,
            ho_khau_repo=ho_khau_repo,
            nhan_khau_repo=nhan_khau_repo,
            tam_tru_repo=tam_tru_repo,
            crypto=crypto,
            audit=audit,
        )

    def list_apartments(self, **kwargs: object) -> list[Apartment]:
        return self.apartments.list_apartments(**kwargs)  # type: ignore[arg-type]

    def create_apartment(self, **kwargs: object) -> Apartment:
        return self.apartments.create_apartment(**kwargs)  # type: ignore[arg-type]

    def list_households(
        self, **kwargs: object
    ) -> tuple[list[tuple[Household, Apartment, Resident | None]], int]:
        return self.apartments.list_households(**kwargs)  # type: ignore[arg-type]

    def get_household_detail(
        self, *, ho_khau_id: int
    ) -> tuple[Household, Apartment, list[Resident], list[HouseholdHistory]]:
        return self.apartments.get_household_detail(ho_khau_id=ho_khau_id)

    def create_household(self, **kwargs: object) -> tuple[Household, Apartment, Resident]:
        return self.apartments.create_household(**kwargs)  # type: ignore[arg-type]

    def update_household(self, **kwargs: object) -> Household:
        return self.apartments.update_household(**kwargs)  # type: ignore[arg-type]

    def change_head_of_household(self, **kwargs: object) -> Household:
        return self.apartments.change_head_of_household(**kwargs)  # type: ignore[arg-type]

    def split_household(self, **kwargs: object) -> tuple[Household, Apartment]:
        return self.apartments.split_household(**kwargs)  # type: ignore[arg-type]

    def format_cccd_for_role(self, nk: Resident, *, can_view_full: bool) -> str | None:
        return self.residents.format_cccd_for_role(nk, can_view_full=can_view_full)

    def list_residents(
        self, **kwargs: object
    ) -> tuple[list[tuple[Resident, Household, Apartment]], int]:
        return self.residents.list_residents(**kwargs)  # type: ignore[arg-type]

    def get_resident_detail(
        self, *, nhan_khau_id: int
    ) -> tuple[Resident, Household, Apartment, list[HouseholdHistory]]:
        return self.residents.get_resident_detail(nhan_khau_id=nhan_khau_id)

    def create_resident(self, **kwargs: object) -> tuple[Resident, Household, Apartment]:
        return self.residents.create_resident(**kwargs)  # type: ignore[arg-type]

    def update_resident(self, **kwargs: object) -> Resident:
        return self.residents.update_resident(**kwargs)  # type: ignore[arg-type]

    def import_residents_excel(
        self, *, actor_id: uuid.UUID, file_bytes: bytes, dry_run: bool, client_ip: str | None
    ) -> dict[str, object]:
        return self.residents.import_residents_excel(
            actor_id=actor_id, file_bytes=file_bytes, dry_run=dry_run, client_ip=client_ip
        )

    def build_migration_template(
        self,
        kind: str,
        *,
        include_samples: bool = True,
        sample_apartment_code: str | None = None,
    ) -> bytes:
        if self._excel is None:
            raise ValueError("Excel parser is not configured.")
        return self._excel.build_migration_template(
            kind,
            include_samples=include_samples,
            sample_apartment_code=sample_apartment_code,
        )

    def list_temp_residence(
        self, **kwargs: object
    ) -> tuple[list[tuple[TempResidenceRecord, Apartment, Resident | None]], int]:
        return self.temp_records.list_temp_residence(**kwargs)  # type: ignore[arg-type]

    def create_temp_residence(
        self, **kwargs: object
    ) -> tuple[TempResidenceRecord, Apartment, Resident | None]:
        return self.temp_records.create_temp_residence(**kwargs)  # type: ignore[arg-type]

    def update_temp_residence(
        self,
        *,
        actor_id: uuid.UUID,
        record_id: int,
        den_ngay: date | None = None,
        ly_do: str | None = None,
        trang_thai: str | None = None,
        client_ip: str | None = None,
    ) -> TempResidenceRecord:
        return self.temp_records.update_temp_residence(
            actor_id=actor_id,
            record_id=record_id,
            den_ngay=den_ngay,
            ly_do=ly_do,
            trang_thai=trang_thai,
            client_ip=client_ip,
        )

    def format_temp_cccd_for_role(
        self, rec: TempResidenceRecord, *, can_view_full: bool
    ) -> str | None:
        return self.temp_records.format_temp_cccd_for_role(rec, can_view_full=can_view_full)

    def get_demographics_stats(self, *, as_of: date | None = None) -> dict[str, object]:
        return self.temp_records.get_demographics_stats(as_of=as_of)


__all__ = ["Decimal", "ResidenceUseCases"]
