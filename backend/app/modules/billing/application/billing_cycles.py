"""Application service for billing periods, price snapshots, and debt generation (UC09)."""

import uuid
from datetime import date

from app.modules.billing.application.fee_catalog import KY_THANG_RE
from app.modules.billing.application.ports import (
    CongNoRepositoryPort,
    DotThuRepositoryPort,
    HouseholdContextQueryPort,
    KhoanThuRepositoryPort,
    MeterReadingRepositoryPort,
    VehicleRepositoryPort,
)
from app.modules.billing.domain.calculator import (
    PriceTier,
    calculate_by_area,
    calculate_by_meter,
    calculate_by_vehicles,
)
from app.modules.billing.domain.entities import (
    ApartmentRef,
    BillingPeriod,
    FeeType,
    HouseholdDebt,
    HouseholdRef,
    MeterReading,
    PeriodFeeSnapshot,
    PriceTierRecord,
)
from app.shared.application.ports import AuditPort, UnitOfWorkPort
from app.shared.domain.exceptions import ConflictError, NotFoundError, ValidationError


class BillingCycleService:
    """Create billing cycles, freeze fee snapshots, generate household debts, and lock periods."""

    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        khoan_thu_repo: KhoanThuRepositoryPort,
        dot_thu_repo: DotThuRepositoryPort,
        cong_no_repo: CongNoRepositoryPort,
        household_ctx: HouseholdContextQueryPort,
        vehicle_repo: VehicleRepositoryPort,
        meter_repo: MeterReadingRepositoryPort,
        audit: AuditPort,
    ) -> None:
        self._uow = uow
        self._khoan_thu = khoan_thu_repo
        self._dot_thu = dot_thu_repo
        self._cong_no = cong_no_repo
        self._households = household_ctx
        self._vehicles = vehicle_repo
        self._meters = meter_repo
        self._audit = audit

    def list_dot_thu(self) -> list[BillingPeriod]:
        with self._uow:
            return self._dot_thu.list_all()

    def get_dot_thu_detail(
        self, *, dot_thu_id: int
    ) -> tuple[
        BillingPeriod,
        list[tuple[PeriodFeeSnapshot, FeeType]],
        list[tuple[HouseholdDebt, HouseholdRef, ApartmentRef, FeeType]],
    ]:
        with self._uow:
            dt = self._dot_thu.get_by_id(dot_thu_id)
            if dt is None:
                raise NotFoundError("Không tìm thấy đợt thu.")
            items = self._dot_thu.list_dot_items(dt.id)
            debts = self._cong_no.list_by_dot_thu(dt.id)
            return dt, items, debts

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
        if han_nop < ngay_bat_dau:
            raise ValidationError("Hạn nộp phải lớn hơn hoặc bằng ngày bắt đầu.")
        if ky_thang is not None and not KY_THANG_RE.match(ky_thang.strip()):
            raise ValidationError("Kỳ tháng phải có định dạng YYYY-MM (VD: 2026-11).")
        unique_fee_ids = list(dict.fromkeys(khoan_thu_ids))
        if not unique_fee_ids:
            raise ValidationError("Đợt thu phải chọn ít nhất 1 khoản thu.")

        with self._uow:
            selected_fees: list[tuple[FeeType, list[PriceTierRecord]]] = []
            for kt_id in unique_fee_ids:
                kt = self._khoan_thu.get_by_id(kt_id)
                if kt is None or not kt.is_active:
                    raise ValidationError(f"Khoản thu #{kt_id} không tồn tại hoặc đã ngưng dùng.")
                selected_fees.append((kt, self._khoan_thu.list_tiers(kt.id)))

            clean_ky = ky_thang.strip() if ky_thang else None
            dot = self._dot_thu.create(
                ten_dot=ten_dot.strip(),
                ky_thang=clean_ky,
                ngay_bat_dau=ngay_bat_dau,
                han_nop=han_nop,
                trang_thai="DANG_THU",
            )

            households = self._households.list_active_households()
            vehicle_counts = self._vehicles.list_active_vehicle_counts_by_household()
            meter_readings = (
                self._meters.list_meter_readings_for_period(clean_ky) if clean_ky else {}
            )

            created_debts = 0
            for kt, tier_records in selected_fees:
                snapshot: list[dict[str, object]] = [
                    {
                        "doi_tuong": t.doi_tuong,
                        "bac_tu": t.bac_tu,
                        "bac_den": t.bac_den,
                        "don_gia": t.don_gia,
                    }
                    for t in tier_records
                ]
                self._dot_thu.add_dot_item(
                    dot_thu_id=dot.id,
                    khoan_thu_id=kt.id,
                    don_gia_ap_dung=kt.don_gia_mac_dinh,
                    bang_gia_snapshot=snapshot or None,
                )

                # BR03: Mandatory fees generate CONG_NO_HO_KHAU; voluntary fees never do.
                if kt.loai != "BAT_BUOC":
                    continue

                price_tiers = [
                    PriceTier(
                        doi_tuong=t.doi_tuong,
                        bac_tu=t.bac_tu,
                        bac_den=t.bac_den,
                        don_gia=t.don_gia,
                    )
                    for t in tier_records
                ]
                for hk, apt in households:
                    amount = self._compute_mandatory_fee(
                        kt=kt,
                        hk=hk,
                        apt=apt,
                        price_tiers=price_tiers,
                        vehicle_counts=vehicle_counts,
                        meter_readings=meter_readings,
                    )
                    self._cong_no.create(
                        dot_thu_id=dot.id,
                        ho_khau_id=hk.id,
                        khoan_thu_id=kt.id,
                        so_tien_phai_nop=amount,
                        so_tien_da_nop=0,
                        trang_thai="DA_DU" if amount == 0 else "CHUA_NOP",
                    )
                    created_debts += 1

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CREATE",
                doi_tuong=f"DOT_THU:{dot.id}",
                du_lieu_thay_doi={
                    "ten_dot": dot.ten_dot,
                    "ky_thang": clean_ky,
                    "khoan_thu_ids": unique_fee_ids,
                    "created_debts": created_debts,
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return dot, created_debts

    def _compute_mandatory_fee(
        self,
        *,
        kt: FeeType,
        hk: HouseholdRef,
        apt: ApartmentRef,
        price_tiers: list[PriceTier],
        vehicle_counts: dict[int, dict[str, int]],
        meter_readings: dict[tuple[int, str], MeterReading],
    ) -> int:
        if kt.cach_tinh == "THEO_M2":
            return calculate_by_area(
                dien_tich_m2=apt.dien_tich_m2,
                don_gia_m2=kt.don_gia_mac_dinh,
            ).amount
        if kt.cach_tinh == "CO_DINH":
            return kt.don_gia_mac_dinh
        if kt.cach_tinh == "THEO_XE":
            return calculate_by_vehicles(
                vehicle_counts=vehicle_counts.get(hk.id, {}), tiers=price_tiers
            ).amount
        if kt.cach_tinh == "THEO_CHI_SO" and kt.loai_dich_vu:
            reading = meter_readings.get((apt.id, kt.loai_dich_vu))
            if reading is None:
                return 0
            return calculate_by_meter(
                chi_so_cu=reading.chi_so_cu,
                chi_so_moi=reading.chi_so_moi,
                don_gia_mac_dinh=kt.don_gia_mac_dinh,
                tiers=price_tiers,
                goi_cuoc=reading.ghi_chu_goi,
            ).amount
        return 0

    def lock_dot_thu(
        self, *, actor_id: uuid.UUID, dot_thu_id: int, client_ip: str | None
    ) -> BillingPeriod:
        with self._uow:
            dot = self._dot_thu.get_by_id(dot_thu_id)
            if dot is None:
                raise NotFoundError("Không tìm thấy đợt thu.")
            if dot.trang_thai == "DA_KHOA":
                raise ConflictError("Đợt thu đã được khóa sổ trước đó.")
            dot.trang_thai = "DA_KHOA"
            dot = self._dot_thu.save(dot)
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPDATE",
                doi_tuong=f"DOT_THU:{dot.id}",
                du_lieu_thay_doi={"trang_thai": "DA_KHOA"},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return dot
