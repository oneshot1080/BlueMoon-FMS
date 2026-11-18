"""Thin coordinating facade over cohesive billing application services."""

import uuid
from datetime import date

from app.modules.billing.application.billing_cycles import BillingCycleService
from app.modules.billing.application.fee_catalog import (
    FeeCatalogService,
    TierInput,
    _validate_fee_config,
    _validate_tiers,
)
from app.modules.billing.application.opening_debt_import import OpeningDebtImportService
from app.modules.billing.application.payment_receipts import PaymentReceiptService
from app.modules.billing.application.ports import (
    BillingExcelParserPort,
    CongNoRepositoryPort,
    DotThuRepositoryPort,
    HouseholdContextQueryPort,
    KhoanThuRepositoryPort,
    MeterReadingRepositoryPort,
    PhieuThuRepositoryPort,
    VehicleRepositoryPort,
)
from app.modules.billing.application.vehicles_meters import VehicleMeterService
from app.modules.billing.domain.allocator import VoluntaryContributionItem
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
from app.shared.application.ports import AuditPort, UnitOfWorkPort

__all__ = ["BillingUseCases", "TierInput", "_validate_fee_config", "_validate_tiers"]


class BillingUseCases:
    """Facade preserving backward-compatible use-case methods for billing routes."""

    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        khoan_thu_repo: KhoanThuRepositoryPort,
        dot_thu_repo: DotThuRepositoryPort,
        cong_no_repo: CongNoRepositoryPort,
        phieu_thu_repo: PhieuThuRepositoryPort,
        household_ctx: HouseholdContextQueryPort,
        vehicle_repo: VehicleRepositoryPort,
        meter_repo: MeterReadingRepositoryPort,
        audit: AuditPort,
        excel_parser: BillingExcelParserPort,
    ) -> None:
        self.fees = FeeCatalogService(
            uow=uow, khoan_thu_repo=khoan_thu_repo, audit=audit
        )
        self.cycles = BillingCycleService(
            uow=uow,
            khoan_thu_repo=khoan_thu_repo,
            dot_thu_repo=dot_thu_repo,
            cong_no_repo=cong_no_repo,
            household_ctx=household_ctx,
            vehicle_repo=vehicle_repo,
            meter_repo=meter_repo,
            audit=audit,
        )
        self.payments = PaymentReceiptService(
            uow=uow,
            khoan_thu_repo=khoan_thu_repo,
            dot_thu_repo=dot_thu_repo,
            cong_no_repo=cong_no_repo,
            phieu_thu_repo=phieu_thu_repo,
            household_ctx=household_ctx,
            audit=audit,
        )
        self.vehicles_meters = VehicleMeterService(
            uow=uow,
            household_ctx=household_ctx,
            vehicle_repo=vehicle_repo,
            meter_repo=meter_repo,
            audit=audit,
            excel_parser=excel_parser,
        )
        self.opening_debts = OpeningDebtImportService(
            uow=uow,
            khoan_thu_repo=khoan_thu_repo,
            dot_thu_repo=dot_thu_repo,
            cong_no_repo=cong_no_repo,
            household_ctx=household_ctx,
            audit=audit,
            excel_parser=excel_parser,
        )

    def list_khoan_thu(
        self, *, is_active: bool | None = None
    ) -> list[tuple[FeeType, list[PriceTierRecord]]]:
        return self.fees.list_khoan_thu(is_active=is_active)

    def create_khoan_thu(
        self,
        *,
        actor_id: uuid.UUID,
        ten_khoan_thu: str,
        loai: str,
        cach_tinh: str,
        loai_dich_vu: str | None,
        don_gia_mac_dinh: int,
        don_vi: str | None,
        tiers: list[TierInput],
        client_ip: str | None,
    ) -> tuple[FeeType, list[PriceTierRecord]]:
        return self.fees.create_khoan_thu(
            actor_id=actor_id,
            ten_khoan_thu=ten_khoan_thu,
            loai=loai,
            cach_tinh=cach_tinh,
            loai_dich_vu=loai_dich_vu,
            don_gia_mac_dinh=don_gia_mac_dinh,
            don_vi=don_vi,
            tiers=tiers,
            client_ip=client_ip,
        )

    def update_khoan_thu(
        self,
        *,
        actor_id: uuid.UUID,
        khoan_thu_id: int,
        ten_khoan_thu: str | None = None,
        don_gia_mac_dinh: int | None = None,
        don_vi: str | None = None,
        is_active: bool | None = None,
        tiers: list[TierInput] | None = None,
        client_ip: str | None = None,
    ) -> tuple[FeeType, list[PriceTierRecord]]:
        return self.fees.update_khoan_thu(
            actor_id=actor_id,
            khoan_thu_id=khoan_thu_id,
            ten_khoan_thu=ten_khoan_thu,
            don_gia_mac_dinh=don_gia_mac_dinh,
            don_vi=don_vi,
            is_active=is_active,
            tiers=tiers,
            client_ip=client_ip,
        )

    def list_dot_thu(self) -> list[BillingPeriod]:
        return self.cycles.list_dot_thu()

    def get_dot_thu_detail(
        self, *, dot_thu_id: int
    ) -> tuple[
        BillingPeriod,
        list[tuple[PeriodFeeSnapshot, FeeType]],
        list[tuple[HouseholdDebt, HouseholdRef, ApartmentRef, FeeType]],
    ]:
        return self.cycles.get_dot_thu_detail(dot_thu_id=dot_thu_id)

    def create_dot_thu(
        self,
        *,
        actor_id: uuid.UUID,
        ten_dot: str,
        ky_thang: str | None,
        ngay_bat_dau: date,
        han_nop: date,
        khoan_thu_ids: list[int],
        client_ip: str | None,
    ) -> tuple[BillingPeriod, int]:
        return self.cycles.create_dot_thu(
            actor_id=actor_id,
            ten_dot=ten_dot,
            ky_thang=ky_thang,
            ngay_bat_dau=ngay_bat_dau,
            han_nop=han_nop,
            khoan_thu_ids=khoan_thu_ids,
            client_ip=client_ip,
        )

    def lock_dot_thu(
        self, *, actor_id: uuid.UUID, dot_thu_id: int, client_ip: str | None
    ) -> BillingPeriod:
        return self.cycles.lock_dot_thu(
            actor_id=actor_id, dot_thu_id=dot_thu_id, client_ip=client_ip
        )

    def get_household_debts(
        self, *, ho_khau_id: int, dot_thu_id: int | None = None
    ) -> dict[str, object]:
        return self.payments.get_household_debts(ho_khau_id=ho_khau_id, dot_thu_id=dot_thu_id)

    def list_receipts(
        self,
        *,
        ho_khau_id: int | None = None,
        dot_thu_id: int | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Receipt, HouseholdRef, ApartmentRef, BillingPeriod]], int]:
        return self.payments.list_receipts(
            ho_khau_id=ho_khau_id,
            dot_thu_id=dot_thu_id,
            trang_thai=trang_thai,
            page=page,
            page_size=page_size,
        )

    def get_receipt_detail(
        self, *, phieu_thu_id: int
    ) -> tuple[
        Receipt,
        HouseholdRef,
        ApartmentRef,
        str | None,
        BillingPeriod,
        str | None,
        list[tuple[ReceiptLine, FeeType]],
    ]:
        return self.payments.get_receipt_detail(phieu_thu_id=phieu_thu_id)

    def create_receipt(
        self,
        *,
        actor_id: uuid.UUID,
        dot_thu_id: int,
        ho_khau_id: int,
        so_tien_nop_bat_buoc: int,
        hinh_thuc_nop: str,
        voluntary_items: list[VoluntaryContributionItem],
        idempotency_key: str | None,
        client_ip: str | None,
    ) -> Receipt:
        return self.payments.create_receipt(
            actor_id=actor_id,
            dot_thu_id=dot_thu_id,
            ho_khau_id=ho_khau_id,
            so_tien_nop_bat_buoc=so_tien_nop_bat_buoc,
            hinh_thuc_nop=hinh_thuc_nop,
            voluntary_items=voluntary_items,
            idempotency_key=idempotency_key,
            client_ip=client_ip,
        )

    def cancel_receipt(
        self,
        *,
        actor_id: uuid.UUID,
        phieu_thu_id: int,
        ly_do_huy: str,
        client_ip: str | None,
    ) -> Receipt:
        return self.payments.cancel_receipt(
            actor_id=actor_id,
            phieu_thu_id=phieu_thu_id,
            ly_do_huy=ly_do_huy,
            client_ip=client_ip,
        )

    def list_vehicles(
        self,
        *,
        ho_khau_id: int | None = None,
        loai_xe: str | None = None,
        trang_thai: str | None = None,
        q: str | None = None,
    ) -> list[tuple[Vehicle, HouseholdRef, ApartmentRef]]:
        return self.vehicles_meters.list_vehicles(
            ho_khau_id=ho_khau_id, loai_xe=loai_xe, trang_thai=trang_thai, q=q
        )

    def create_vehicle(
        self,
        *,
        actor_id: uuid.UUID,
        ho_khau_id: int,
        loai_xe: str,
        bien_so: str,
        ngay_bat_dau: date,
        client_ip: str | None,
    ) -> tuple[Vehicle, HouseholdRef, ApartmentRef]:
        return self.vehicles_meters.create_vehicle(
            actor_id=actor_id,
            ho_khau_id=ho_khau_id,
            loai_xe=loai_xe,
            bien_so=bien_so,
            ngay_bat_dau=ngay_bat_dau,
            client_ip=client_ip,
        )

    def cancel_vehicle(
        self, *, actor_id: uuid.UUID, vehicle_id: int, client_ip: str | None
    ) -> Vehicle:
        return self.vehicles_meters.cancel_vehicle(
            actor_id=actor_id, vehicle_id=vehicle_id, client_ip=client_ip
        )

    def import_vehicles_excel(
        self,
        *,
        actor_id: uuid.UUID,
        file_bytes: bytes,
        dry_run: bool,
        client_ip: str | None,
    ) -> dict[str, object]:
        return self.vehicles_meters.import_vehicles_excel(
            actor_id=actor_id, file_bytes=file_bytes, dry_run=dry_run, client_ip=client_ip
        )

    def list_meter_readings(
        self, *, ky_thang: str | None = None, loai_dich_vu: str | None = None, q: str | None = None
    ) -> list[tuple[MeterReading, ApartmentRef]]:
        return self.vehicles_meters.list_meter_readings(
            ky_thang=ky_thang, loai_dich_vu=loai_dich_vu, q=q
        )

    def upsert_meter_reading(
        self,
        *,
        actor_id: uuid.UUID,
        can_ho_id: int,
        ky_thang: str,
        loai_dich_vu: str,
        chi_so_cu: int,
        chi_so_moi: int,
        ghi_chu_goi: str | None,
        client_ip: str | None,
    ) -> MeterReading:
        return self.vehicles_meters.upsert_meter_reading(
            actor_id=actor_id,
            can_ho_id=can_ho_id,
            ky_thang=ky_thang,
            loai_dich_vu=loai_dich_vu,
            chi_so_cu=chi_so_cu,
            chi_so_moi=chi_so_moi,
            ghi_chu_goi=ghi_chu_goi,
            client_ip=client_ip,
        )

    def import_meter_readings_excel(
        self,
        *,
        actor_id: uuid.UUID,
        file_bytes: bytes,
        dry_run: bool,
        client_ip: str | None,
    ) -> dict[str, object]:
        return self.vehicles_meters.import_meter_readings_excel(
            actor_id=actor_id, file_bytes=file_bytes, dry_run=dry_run, client_ip=client_ip
        )

    def import_opening_debts_excel(
        self,
        *,
        actor_id: uuid.UUID,
        file_bytes: bytes,
        dry_run: bool,
        client_ip: str | None,
    ) -> dict[str, object]:
        return self.opening_debts.import_opening_debts_excel(
            actor_id=actor_id, file_bytes=file_bytes, dry_run=dry_run, client_ip=client_ip
        )
