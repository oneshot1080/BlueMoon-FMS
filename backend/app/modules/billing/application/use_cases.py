import re
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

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
    BillingExcelParserPort,
    CongNoRepositoryPort,
    DotThuRepositoryPort,
    KhoanThuRepositoryPort,
    PhieuThuRepositoryPort,
)
from app.modules.billing.domain.allocator import (
    AllocationLine,
    OpenDebtItem,
    VoluntaryContributionItem,
    allocate_payment,
    reverse_payment_allocations,
)
from app.modules.billing.domain.calculator import (
    PriceTier,
    calculate_by_area,
    calculate_by_meter,
    calculate_by_vehicles,
)
from app.modules.billing.domain.excel_imports import (
    VALID_METER_SERVICES,
    VALID_VEHICLE_TYPES,
    BillingImportError,
)
from app.modules.residence.adapters.outbound.models import CanHoORM, HoKhauORM, PhuongTienORM
from app.shared.application.ports import AuditPort, UnitOfWorkPort
from app.shared.domain.exceptions import ConflictError, NotFoundError, ValidationError

VALID_FEE_TYPES = frozenset({"BAT_BUOC", "TU_NGUYEN"})
VALID_CALC_METHODS = frozenset({"THEO_M2", "THEO_XE", "THEO_CHI_SO", "CO_DINH", "TU_NGUYEN"})
VALID_SERVICE_TYPES = frozenset({"DIEN", "NUOC", "INTERNET"})
VALID_PAYMENT_METHODS = frozenset({"TIEN_MAT", "CHUYEN_KHOAN"})
_KY_THANG_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


@dataclass(frozen=True)
class TierInput:
    doi_tuong: str | None
    bac_tu: int
    bac_den: int | None
    don_gia: int


def _validate_tiers(tiers: list[TierInput]) -> None:
    for t in tiers:
        if t.bac_tu < 0 or t.don_gia < 0:
            raise ValidationError("Bậc giá và đơn giá không được âm.")
        if t.bac_den is not None and t.bac_den < t.bac_tu:
            raise ValidationError("Bậc đến (bac_den) phải lớn hơn hoặc bằng bậc từ (bac_tu).")


def _validate_fee_config(
    *, loai: str, cach_tinh: str, loai_dich_vu: str | None, don_gia_mac_dinh: int
) -> None:
    if loai not in VALID_FEE_TYPES:
        raise ValidationError("Loại khoản thu phải là BAT_BUOC hoặc TU_NGUYEN.")
    if cach_tinh not in VALID_CALC_METHODS:
        raise ValidationError("Cách tính khoản thu không hợp lệ.")
    if loai == "TU_NGUYEN" and cach_tinh != "TU_NGUYEN":
        raise ValidationError("Khoản thu tự nguyện phải có cách tính là TU_NGUYEN.")
    if loai == "BAT_BUOC" and cach_tinh == "TU_NGUYEN":
        raise ValidationError("Khoản thu bắt buộc không thể dùng cách tính TU_NGUYEN.")
    if cach_tinh == "THEO_CHI_SO":
        if loai_dich_vu not in VALID_SERVICE_TYPES:
            raise ValidationError(
                "Khoản tính THEO_CHI_SO phải chọn loại dịch vụ (DIEN/NUOC/INTERNET)."
            )
    elif loai_dich_vu is not None:
        raise ValidationError("Chỉ khoản tính THEO_CHI_SO mới gắn loại dịch vụ.")
    if don_gia_mac_dinh < 0:
        raise ValidationError("Đơn giá mặc định không được âm.")


class BillingUseCases:
    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        khoan_thu_repo: KhoanThuRepositoryPort,
        dot_thu_repo: DotThuRepositoryPort,
        cong_no_repo: CongNoRepositoryPort,
        phieu_thu_repo: PhieuThuRepositoryPort,
        context_query: BillingContextQueryPort,
        audit: AuditPort,
        excel_parser: BillingExcelParserPort,
    ) -> None:
        self._uow = uow
        self._khoan_thu = khoan_thu_repo
        self._dot_thu = dot_thu_repo
        self._cong_no = cong_no_repo
        self._phieu_thu = phieu_thu_repo
        self._ctx = context_query
        self._audit = audit
        self._excel = excel_parser

    # ── UC08: Khoản thu & Bảng giá ───────────────────────────────────────────────

    def list_khoan_thu(
        self, *, is_active: bool | None = None
    ) -> list[tuple[KhoanThuORM, list[BangGiaBacThangORM]]]:
        with self._uow:
            items = self._khoan_thu.list_all(is_active=is_active)
            return [(kt, self._khoan_thu.list_tiers(kt.id)) for kt in items]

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
    ) -> tuple[KhoanThuORM, list[BangGiaBacThangORM]]:
        _validate_fee_config(
            loai=loai,
            cach_tinh=cach_tinh,
            loai_dich_vu=loai_dich_vu,
            don_gia_mac_dinh=don_gia_mac_dinh,
        )
        _validate_tiers(tiers)

        with self._uow:
            kt = KhoanThuORM(
                ten_khoan_thu=ten_khoan_thu.strip(),
                loai=loai,
                cach_tinh=cach_tinh,
                loai_dich_vu=loai_dich_vu,
                don_gia_mac_dinh=don_gia_mac_dinh,
                don_vi=don_vi.strip() if don_vi else None,
                is_active=True,
            )
            self._khoan_thu.add(kt)
            self._ctx.flush()

            tier_orms = [
                BangGiaBacThangORM(
                    khoan_thu_id=kt.id,
                    doi_tuong=t.doi_tuong.strip() if t.doi_tuong else None,
                    bac_tu=t.bac_tu,
                    bac_den=t.bac_den,
                    don_gia=t.don_gia,
                )
                for t in tiers
            ]
            if tier_orms:
                self._khoan_thu.replace_tiers(kt.id, tier_orms)

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CREATE",
                doi_tuong=f"KHOAN_THU:{kt.id}",
                du_lieu_thay_doi={
                    "ten_khoan_thu": kt.ten_khoan_thu,
                    "loai": loai,
                    "cach_tinh": cach_tinh,
                    "don_gia_mac_dinh": don_gia_mac_dinh,
                    "tier_count": len(tier_orms),
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return kt, self._khoan_thu.list_tiers(kt.id)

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
    ) -> tuple[KhoanThuORM, list[BangGiaBacThangORM]]:
        if don_gia_mac_dinh is not None and don_gia_mac_dinh < 0:
            raise ValidationError("Đơn giá mặc định không được âm.")
        if tiers is not None:
            _validate_tiers(tiers)

        with self._uow:
            kt = self._khoan_thu.get_by_id(khoan_thu_id)
            if kt is None:
                raise NotFoundError("Không tìm thấy khoản thu.")

            changes: dict[str, object] = {}
            if ten_khoan_thu is not None:
                kt.ten_khoan_thu = ten_khoan_thu.strip()
                changes["ten_khoan_thu"] = kt.ten_khoan_thu
            if don_gia_mac_dinh is not None:
                changes["don_gia_cu"] = int(kt.don_gia_mac_dinh)
                kt.don_gia_mac_dinh = don_gia_mac_dinh
                changes["don_gia_moi"] = don_gia_mac_dinh
            if don_vi is not None:
                kt.don_vi = don_vi.strip() or None
                changes["don_vi"] = kt.don_vi
            if is_active is not None:
                kt.is_active = is_active
                changes["is_active"] = is_active
            if tiers is not None:
                tier_orms = [
                    BangGiaBacThangORM(
                        khoan_thu_id=kt.id,
                        doi_tuong=t.doi_tuong.strip() if t.doi_tuong else None,
                        bac_tu=t.bac_tu,
                        bac_den=t.bac_den,
                        don_gia=t.don_gia,
                    )
                    for t in tiers
                ]
                self._khoan_thu.replace_tiers(kt.id, tier_orms)
                changes["tier_count"] = len(tier_orms)

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPDATE",
                doi_tuong=f"KHOAN_THU:{kt.id}",
                du_lieu_thay_doi=changes,
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return kt, self._khoan_thu.list_tiers(kt.id)

    # ── UC09: Đợt thu gộp khoản & Snapshot giá ───────────────────────────────────

    def list_dot_thu(self) -> list[DotThuORM]:
        with self._uow:
            return self._dot_thu.list_all()

    def get_dot_thu_detail(
        self, *, dot_thu_id: int
    ) -> tuple[
        DotThuORM,
        list[tuple[DotThuKhoanThuORM, KhoanThuORM]],
        list[tuple[CongNoHoKhauORM, HoKhauORM, CanHoORM, KhoanThuORM]],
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
    ) -> tuple[DotThuORM, int]:
        if han_nop < ngay_bat_dau:
            raise ValidationError("Hạn nộp phải lớn hơn hoặc bằng ngày bắt đầu.")
        if ky_thang is not None and not _KY_THANG_RE.match(ky_thang.strip()):
            raise ValidationError("Kỳ tháng phải có định dạng YYYY-MM (VD: 2026-11).")
        unique_fee_ids = list(dict.fromkeys(khoan_thu_ids))
        if not unique_fee_ids:
            raise ValidationError("Đợt thu phải chọn ít nhất 1 khoản thu.")

        with self._uow:
            selected_fees: list[tuple[KhoanThuORM, list[BangGiaBacThangORM]]] = []
            for kt_id in unique_fee_ids:
                kt = self._khoan_thu.get_by_id(kt_id)
                if kt is None or not kt.is_active:
                    raise ValidationError(f"Khoản thu #{kt_id} không tồn tại hoặc đã ngưng dùng.")
                selected_fees.append((kt, self._khoan_thu.list_tiers(kt.id)))

            clean_ky = ky_thang.strip() if ky_thang else None
            dot = DotThuORM(
                ten_dot=ten_dot.strip(),
                ky_thang=clean_ky,
                ngay_bat_dau=ngay_bat_dau,
                han_nop=han_nop,
                trang_thai="DANG_THU",
            )
            self._dot_thu.add(dot)
            self._ctx.flush()

            households = self._ctx.list_active_households()
            vehicle_counts = self._ctx.list_active_vehicle_counts_by_household()
            meter_readings = self._ctx.list_meter_readings_for_period(clean_ky) if clean_ky else {}

            created_debts = 0
            for kt, tier_orms in selected_fees:
                snapshot = [
                    {
                        "doi_tuong": t.doi_tuong,
                        "bac_tu": t.bac_tu,
                        "bac_den": t.bac_den,
                        "don_gia": int(t.don_gia),
                    }
                    for t in tier_orms
                ]
                self._dot_thu.add_dot_item(
                    DotThuKhoanThuORM(
                        dot_thu_id=dot.id,
                        khoan_thu_id=kt.id,
                        don_gia_ap_dung=int(kt.don_gia_mac_dinh),
                        bang_gia_snapshot=snapshot or None,
                    )
                )

                # BR03: Mandatory fees generate CONG_NO_HO_KHAU; voluntary fees never do.
                if kt.loai != "BAT_BUOC":
                    continue

                price_tiers = [
                    PriceTier(
                        doi_tuong=t.doi_tuong,
                        bac_tu=t.bac_tu,
                        bac_den=t.bac_den,
                        don_gia=int(t.don_gia),
                    )
                    for t in tier_orms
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
                    self._cong_no.add(
                        CongNoHoKhauORM(
                            dot_thu_id=dot.id,
                            ho_khau_id=hk.id,
                            khoan_thu_id=kt.id,
                            so_tien_phai_nop=amount,
                            so_tien_da_nop=0,
                            trang_thai="DA_DU" if amount == 0 else "CHUA_NOP",
                        )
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
        kt: KhoanThuORM,
        hk: HoKhauORM,
        apt: CanHoORM,
        price_tiers: list[PriceTier],
        vehicle_counts: dict[int, dict[str, int]],
        meter_readings: dict[tuple[int, str], object],
    ) -> int:
        if kt.cach_tinh == "THEO_M2":
            return calculate_by_area(
                dien_tich_m2=Decimal(str(apt.dien_tich_m2)),
                don_gia_m2=int(kt.don_gia_mac_dinh),
            ).amount
        if kt.cach_tinh == "CO_DINH":
            return int(kt.don_gia_mac_dinh)
        if kt.cach_tinh == "THEO_XE":
            return calculate_by_vehicles(
                vehicle_counts=vehicle_counts.get(hk.id, {}), tiers=price_tiers
            ).amount
        if kt.cach_tinh == "THEO_CHI_SO" and kt.loai_dich_vu:
            reading = meter_readings.get((apt.id, kt.loai_dich_vu))
            if reading is None:
                return 0
            return calculate_by_meter(
                chi_so_cu=reading.chi_so_cu,  # type: ignore[attr-defined]
                chi_so_moi=reading.chi_so_moi,  # type: ignore[attr-defined]
                don_gia_mac_dinh=int(kt.don_gia_mac_dinh),
                tiers=price_tiers,
                goi_cuoc=reading.ghi_chu_goi,  # type: ignore[attr-defined]
            ).amount
        return 0

    def lock_dot_thu(
        self, *, actor_id: uuid.UUID, dot_thu_id: int, client_ip: str | None
    ) -> DotThuORM:
        with self._uow:
            dot = self._dot_thu.get_by_id(dot_thu_id)
            if dot is None:
                raise NotFoundError("Không tìm thấy đợt thu.")
            if dot.trang_thai == "DA_KHOA":
                raise ConflictError("Đợt thu đã được khóa sổ trước đó.")
            dot.trang_thai = "DA_KHOA"
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPDATE",
                doi_tuong=f"DOT_THU:{dot.id}",
                du_lieu_thay_doi={"trang_thai": "DA_KHOA"},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return dot

    # ── UC10 & UC19: Công nợ, Nộp tiền (FOR UPDATE) & Hủy phiếu thu ──────────────

    def get_household_debts(
        self, *, ho_khau_id: int, dot_thu_id: int | None = None
    ) -> dict[str, object]:
        with self._uow:
            hk_info = self._ctx.get_household_detail(ho_khau_id)
            if hk_info is None:
                raise NotFoundError("Không tìm thấy hộ khẩu.")
            hk, apt, head_name = hk_info
            rows = self._cong_no.list_by_household_readonly(ho_khau_id)

            target_dot_id = dot_thu_id
            if target_dot_id is None and rows:
                target_dot_id = max(dt.id for _cn, dt, _kt in rows)

            current_debts = []
            previous_debts = []
            total_remaining = 0

            for cn, dt, kt in rows:
                con_lai = max(0, int(cn.so_tien_phai_nop) - int(cn.so_tien_da_nop))
                item = {
                    "cong_no_id": cn.id,
                    "dot_thu_id": dt.id,
                    "ten_dot": dt.ten_dot,
                    "dot_trang_thai": dt.trang_thai,
                    "khoan_thu_id": kt.id,
                    "ten_khoan_thu": kt.ten_khoan_thu,
                    "so_tien_phai_nop": int(cn.so_tien_phai_nop),
                    "so_tien_da_nop": int(cn.so_tien_da_nop),
                    "con_lai": con_lai,
                    "trang_thai": cn.trang_thai,
                }
                if con_lai > 0 and dt.trang_thai == "DANG_THU":
                    total_remaining += con_lai
                if target_dot_id is not None and dt.id == target_dot_id:
                    current_debts.append(item)
                elif con_lai > 0:
                    previous_debts.append(item)

            voluntary_items = [
                {
                    "khoan_thu_id": kt.id,
                    "ten_khoan_thu": kt.ten_khoan_thu,
                    "don_vi": kt.don_vi,
                }
                for kt in self._khoan_thu.list_all(is_active=True)
                if kt.loai == "TU_NGUYEN"
            ]

            return {
                "ho_khau_id": hk.id,
                "ma_ho_khau": hk.ma_ho_khau,
                "ma_can_ho": apt.ma_can_ho,
                "ten_chu_ho": head_name,
                "target_dot_thu_id": target_dot_id,
                "total_remaining": total_remaining,
                "current_debts": current_debts,
                "previous_debts": previous_debts,
                "voluntary_items": voluntary_items,
            }

    def list_receipts(
        self,
        *,
        ho_khau_id: int | None = None,
        dot_thu_id: int | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[PhieuThuORM, HoKhauORM, CanHoORM, DotThuORM]], int]:
        with self._uow:
            return self._phieu_thu.list_paginated(
                ho_khau_id=ho_khau_id,
                dot_thu_id=dot_thu_id,
                trang_thai=trang_thai,
                page=page,
                page_size=page_size,
            )

    def get_receipt_detail(
        self, *, phieu_thu_id: int
    ) -> tuple[
        PhieuThuORM,
        HoKhauORM,
        CanHoORM,
        str | None,
        DotThuORM,
        str | None,
        list[tuple[ChiTietPhieuThuORM, KhoanThuORM]],
    ]:
        with self._uow:
            pt = self._phieu_thu.get_by_id(phieu_thu_id)
            if pt is None:
                raise NotFoundError("Không tìm thấy phiếu thu.")
            hk_info = self._ctx.get_household_detail(pt.ho_khau_id)
            assert hk_info is not None
            hk, apt, head_name = hk_info
            dot = self._dot_thu.get_by_id(pt.dot_thu_id)
            assert dot is not None
            collector_name = self._ctx.get_collector_name(pt.nguoi_thu_id)
            lines = self._phieu_thu.list_lines(pt.id)
            return pt, hk, apt, head_name, dot, collector_name, lines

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
    ) -> PhieuThuORM:
        if hinh_thuc_nop not in VALID_PAYMENT_METHODS:
            raise ValidationError("Hình thức nộp phải là TIEN_MAT hoặc CHUYEN_KHOAN.")
        clean_idem = idempotency_key.strip() if idempotency_key else None
        if clean_idem == "":
            clean_idem = None
        if clean_idem and len(clean_idem) > 64:
            raise ValidationError("Idempotency-Key không được vượt quá 64 ký tự.")

        with self._uow:
            if clean_idem:
                existing = self._phieu_thu.get_by_idempotency_key(clean_idem)
                if existing is not None:
                    if existing.ho_khau_id != ho_khau_id or existing.dot_thu_id != dot_thu_id:
                        raise ConflictError(
                            "Idempotency-Key đã được sử dụng cho giao dịch/hộ khẩu khác."
                        )
                    return existing

            dot = self._dot_thu.get_by_id(dot_thu_id)
            if dot is None:
                raise NotFoundError("Không tìm thấy đợt thu.")
            if dot.trang_thai == "DA_KHOA":
                raise ConflictError("Đợt thu đã khóa sổ (DA_KHOA), không thể thu thêm.")

            hk_info = self._ctx.get_household_detail(ho_khau_id)
            if hk_info is None:
                raise NotFoundError("Không tìm thấy hộ khẩu.")

            for v in voluntary_items:
                kt = self._khoan_thu.get_by_id(v.khoan_thu_id)
                if kt is None or not kt.is_active or kt.loai != "TU_NGUYEN":
                    raise ValidationError(
                        f"Khoản đóng góp tự nguyện #{v.khoan_thu_id} không hợp lệ."
                    )

            # Row-level pessimistic lock on all debt rows of this household (FOR UPDATE)
            locked_rows = self._cong_no.list_by_household_for_update(ho_khau_id)
            debt_orm_map = {cn.id: cn for cn, _dt, _kt in locked_rows}
            open_debts = [
                OpenDebtItem(
                    cong_no_id=cn.id,
                    dot_thu_id=dt.id,
                    khoan_thu_id=cn.khoan_thu_id,
                    so_tien_phai_nop=int(cn.so_tien_phai_nop),
                    so_tien_da_nop=int(cn.so_tien_da_nop),
                    is_dot_locked=(dt.trang_thai == "DA_KHOA"),
                )
                for cn, dt, _kt in locked_rows
                if dt.id <= dot_thu_id
                and (int(cn.so_tien_phai_nop) - int(cn.so_tien_da_nop)) > 0
                and dt.trang_thai == "DANG_THU"
            ]

            allocations, updates = allocate_payment(
                so_tien_nop_bat_buoc=so_tien_nop_bat_buoc,
                open_debts=open_debts,
                voluntary_items=voluntary_items,
            )

            total_amount = sum(a.so_tien_phan_bo for a in allocations)
            temp_code = f"PT-TMP-{uuid.uuid4().hex[:12].upper()}"
            pt = PhieuThuORM(
                ma_phieu_thu=temp_code,
                dot_thu_id=dot_thu_id,
                ho_khau_id=ho_khau_id,
                tong_tien_nop=total_amount,
                hinh_thuc_nop=hinh_thuc_nop,
                nguoi_thu_id=actor_id,
                trang_thai="HIEU_LUC",
                idempotency_key=clean_idem,
            )
            self._phieu_thu.add(pt)
            self._ctx.flush()
            pt.ma_phieu_thu = f"PT-{date.today().strftime('%Y%m%d')}-{pt.id:05d}"

            for a in allocations:
                self._phieu_thu.add_line(
                    ChiTietPhieuThuORM(
                        phieu_thu_id=pt.id,
                        cong_no_id=a.cong_no_id,
                        khoan_thu_id=a.khoan_thu_id,
                        so_tien_phan_bo=a.so_tien_phan_bo,
                    )
                )

            for u in updates:
                row = debt_orm_map[u.cong_no_id]
                row.so_tien_da_nop = u.so_tien_da_nop_moi
                row.trang_thai = u.trang_thai_moi

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CREATE",
                doi_tuong=f"PHIEU_THU:{pt.id}",
                du_lieu_thay_doi={
                    "ma_phieu_thu": pt.ma_phieu_thu,
                    "ho_khau_id": ho_khau_id,
                    "dot_thu_id": dot_thu_id,
                    "tong_tien_nop": total_amount,
                    "hinh_thuc_nop": hinh_thuc_nop,
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return pt

    def cancel_receipt(
        self,
        *,
        actor_id: uuid.UUID,
        phieu_thu_id: int,
        ly_do_huy: str,
        client_ip: str | None,
    ) -> PhieuThuORM:
        reason = ly_do_huy.strip()
        if len(reason) < 3:
            raise ValidationError("Vui lòng nhập lý do hủy phiếu thu (tối thiểu 3 ký tự).")

        with self._uow:
            pt = self._phieu_thu.get_by_id(phieu_thu_id)
            if pt is None:
                raise NotFoundError("Không tìm thấy phiếu thu.")
            if pt.trang_thai == "DA_HUY":
                raise ConflictError("Phiếu thu này đã bị hủy trước đó (BR04).")

            line_pairs = self._phieu_thu.list_lines(pt.id)
            receipt_lines = [
                AllocationLine(
                    cong_no_id=line.cong_no_id,
                    khoan_thu_id=line.khoan_thu_id,
                    so_tien_phan_bo=int(line.so_tien_phan_bo),
                )
                for line, _kt in line_pairs
            ]
            cong_no_ids = [line.cong_no_id for line in receipt_lines if line.cong_no_id is not None]
            locked_debts = self._cong_no.get_by_ids_for_update(cong_no_ids)

            current_debt_items = {
                cid: OpenDebtItem(
                    cong_no_id=cn.id,
                    dot_thu_id=cn.dot_thu_id,
                    khoan_thu_id=cn.khoan_thu_id,
                    so_tien_phai_nop=int(cn.so_tien_phai_nop),
                    so_tien_da_nop=int(cn.so_tien_da_nop),
                    is_dot_locked=(dt.trang_thai == "DA_KHOA"),
                )
                for cid, (cn, dt) in locked_debts.items()
            }

            updates = reverse_payment_allocations(
                receipt_lines=receipt_lines, current_debts=current_debt_items
            )
            for u in updates:
                cn, _dt = locked_debts[u.cong_no_id]
                cn.so_tien_da_nop = u.so_tien_da_nop_moi
                cn.trang_thai = u.trang_thai_moi

            pt.trang_thai = "DA_HUY"
            pt.ly_do_huy = reason

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CANCEL",
                doi_tuong=f"PHIEU_THU:{pt.id}",
                du_lieu_thay_doi={
                    "ma_phieu_thu": pt.ma_phieu_thu,
                    "ly_do_huy": reason,
                    "reversed_debt_ids": cong_no_ids,
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return pt

    # ── Sprint 4: Phương tiện (UC11) ─────────────────────────────────────────────

    def list_vehicles(
        self,
        *,
        ho_khau_id: int | None = None,
        loai_xe: str | None = None,
        trang_thai: str | None = None,
        q: str | None = None,
    ) -> list[tuple[PhuongTienORM, HoKhauORM, CanHoORM]]:
        with self._uow:
            rows = self._ctx.list_vehicles(
                ho_khau_id=ho_khau_id, loai_xe=loai_xe, trang_thai=trang_thai, q=q
            )
            return rows  # type: ignore[return-value]

    def create_vehicle(
        self,
        *,
        actor_id: uuid.UUID,
        ho_khau_id: int,
        loai_xe: str,
        bien_so: str,
        ngay_bat_dau: date,
        client_ip: str | None,
    ) -> tuple[PhuongTienORM, HoKhauORM, CanHoORM]:
        if loai_xe not in VALID_VEHICLE_TYPES:
            raise ValidationError("Loại xe phải là XE_MAY, O_TO hoặc XE_DIEN.")
        clean_plate = bien_so.strip().upper()
        if len(clean_plate) < 4:
            raise ValidationError("Biển số xe không hợp lệ.")

        with self._uow:
            hk_info = self._ctx.get_household_detail(ho_khau_id)
            if hk_info is None or hk_info[0].trang_thai != "HIEU_LUC":
                raise NotFoundError("Hộ khẩu không tồn tại hoặc đã đóng.")
            hk, apt, _head = hk_info
            if self._ctx.get_active_vehicle_by_plate(clean_plate) is not None:
                raise ConflictError(f"Biển số '{clean_plate}' đang được đăng ký gửi tại chung cư.")
            v = PhuongTienORM(
                ho_khau_id=hk.id,
                loai_xe=loai_xe,
                bien_so=clean_plate,
                ngay_bat_dau=ngay_bat_dau,
                trang_thai="DANG_GUI",
            )
            self._ctx.add_vehicle(v)
            self._ctx.flush()
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CREATE",
                doi_tuong=f"PHUONG_TIEN:{v.id}",
                du_lieu_thay_doi={"ho_khau_id": hk.id, "loai_xe": loai_xe, "bien_so": clean_plate},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return v, hk, apt

    def cancel_vehicle(
        self, *, actor_id: uuid.UUID, vehicle_id: int, client_ip: str | None
    ) -> PhuongTienORM:
        with self._uow:
            v = self._ctx.get_vehicle_by_id(vehicle_id)
            if v is None:
                raise NotFoundError("Không tìm thấy phương tiện.")
            assert isinstance(v, PhuongTienORM)
            v.trang_thai = "DA_HUY"
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPDATE",
                doi_tuong=f"PHUONG_TIEN:{v.id}",
                du_lieu_thay_doi={"trang_thai": "DA_HUY", "bien_so": v.bien_so},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return v

    def import_vehicles_excel(
        self,
        *,
        actor_id: uuid.UUID,
        file_bytes: bytes,
        dry_run: bool,
        client_ip: str | None,
    ) -> dict[str, object]:
        parsed, row_errors = self._excel.parse_vehicles(file_bytes)
        errors: list[BillingImportError] = list(row_errors)
        resolved: list[tuple[int, str, str, date]] = []

        with self._uow:
            for row in parsed:
                apt = self._ctx.get_apartment_by_code(row.ma_can_ho)
                if apt is None:
                    errors.append(
                        BillingImportError(
                            row.row_number, "ma_can_ho", f"Không thấy căn hộ {row.ma_can_ho}."
                        )
                    )
                    continue
                hk = self._ctx.get_active_household_by_apartment(apt.id)
                if hk is None:
                    errors.append(
                        BillingImportError(
                            row.row_number, "ma_can_ho", f"Căn hộ {row.ma_can_ho} chưa có hộ khẩu."
                        )
                    )
                    continue
                if self._ctx.get_active_vehicle_by_plate(row.bien_so) is not None:
                    errors.append(
                        BillingImportError(
                            row.row_number, "bien_so", f"Biển số {row.bien_so} đã đang gửi."
                        )
                    )
                    continue
                resolved.append((hk.id, row.loai_xe, row.bien_so, row.ngay_bat_dau))

            if dry_run or errors:
                return {
                    "dry_run": dry_run,
                    "committed": False,
                    "total_rows": len(parsed) + len(row_errors),
                    "imported_count": len(resolved) if not errors else 0,
                    "errors": [
                        {"row_number": e.row_number, "field": e.field, "message": e.message}
                        for e in errors
                    ],
                }

            for hk_id, loai_xe, bien_so, start_d in resolved:
                self._ctx.add_vehicle(
                    PhuongTienORM(
                        ho_khau_id=hk_id,
                        loai_xe=loai_xe,
                        bien_so=bien_so,
                        ngay_bat_dau=start_d,
                        trang_thai="DANG_GUI",
                    )
                )
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="IMPORT",
                doi_tuong="PHUONG_TIEN:EXCEL",
                du_lieu_thay_doi={"imported_count": len(resolved)},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return {
                "dry_run": False,
                "committed": True,
                "total_rows": len(parsed),
                "imported_count": len(resolved),
                "errors": [],
            }

    # ── Sprint 4: Chỉ số Điện / Nước / Internet (UC12) ───────────────────────────

    def list_meter_readings(
        self, *, ky_thang: str | None = None, loai_dich_vu: str | None = None, q: str | None = None
    ) -> list[tuple[ChiSoDichVuORM, CanHoORM]]:
        with self._uow:
            return self._ctx.list_meter_readings(ky_thang=ky_thang, loai_dich_vu=loai_dich_vu, q=q)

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
    ) -> ChiSoDichVuORM:
        if not _KY_THANG_RE.match(ky_thang.strip()):
            raise ValidationError("Kỳ tháng phải có dạng YYYY-MM.")
        if loai_dich_vu not in VALID_METER_SERVICES:
            raise ValidationError("Loại dịch vụ phải là DIEN, NUOC hoặc INTERNET.")
        if chi_so_cu < 0 or chi_so_moi < chi_so_cu:
            raise ValidationError("Chỉ số cũ >= 0 và chỉ số mới >= chỉ số cũ.")

        with self._uow:
            row = self._ctx.upsert_meter_reading(
                can_ho_id=can_ho_id,
                ky_thang=ky_thang.strip(),
                loai_dich_vu=loai_dich_vu,
                chi_so_cu=chi_so_cu,
                chi_so_moi=chi_so_moi,
                ghi_chu_goi=ghi_chu_goi.strip() if ghi_chu_goi else None,
            )
            self._ctx.flush()
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPSERT",
                doi_tuong=f"CHI_SO_DICH_VU:{row.id}",
                du_lieu_thay_doi={
                    "can_ho_id": can_ho_id,
                    "ky_thang": ky_thang,
                    "loai_dich_vu": loai_dich_vu,
                    "usage": chi_so_moi - chi_so_cu,
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return row

    def import_meter_readings_excel(
        self,
        *,
        actor_id: uuid.UUID,
        file_bytes: bytes,
        dry_run: bool,
        client_ip: str | None,
    ) -> dict[str, object]:
        parsed, row_errors = self._excel.parse_meter_readings(file_bytes)
        errors: list[BillingImportError] = list(row_errors)
        resolved: list[tuple[int, str, str, int, int, str | None]] = []

        with self._uow:
            for row in parsed:
                apt = self._ctx.get_apartment_by_code(row.ma_can_ho)
                if apt is None:
                    errors.append(
                        BillingImportError(
                            row.row_number, "ma_can_ho", f"Không thấy căn hộ {row.ma_can_ho}."
                        )
                    )
                    continue
                resolved.append(
                    (
                        apt.id,
                        row.ky_thang,
                        row.loai_dich_vu,
                        row.chi_so_cu,
                        row.chi_so_moi,
                        row.ghi_chu_goi,
                    )
                )

            if dry_run or errors:
                return {
                    "dry_run": dry_run,
                    "committed": False,
                    "total_rows": len(parsed) + len(row_errors),
                    "imported_count": len(resolved) if not errors else 0,
                    "errors": [
                        {"row_number": e.row_number, "field": e.field, "message": e.message}
                        for e in errors
                    ],
                }

            for can_ho_id, ky, svc, cu, moi, note in resolved:
                self._ctx.upsert_meter_reading(
                    can_ho_id=can_ho_id,
                    ky_thang=ky,
                    loai_dich_vu=svc,
                    chi_so_cu=cu,
                    chi_so_moi=moi,
                    ghi_chu_goi=note,
                )
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="IMPORT",
                doi_tuong="CHI_SO_DICH_VU:EXCEL",
                du_lieu_thay_doi={"imported_count": len(resolved)},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return {
                "dry_run": False,
                "committed": True,
                "total_rows": len(parsed),
                "imported_count": len(resolved),
                "errors": [],
            }

    # ── Sprint 4: Import Công nợ tồn đầu kỳ (UC20 Bước 4) ────────────────────────

    def import_opening_debts_excel(
        self,
        *,
        actor_id: uuid.UUID,
        file_bytes: bytes,
        dry_run: bool,
        client_ip: str | None,
    ) -> dict[str, object]:
        parsed, row_errors = self._excel.parse_opening_debts(file_bytes)
        errors: list[BillingImportError] = list(row_errors)
        resolved: list[tuple[int, int, date]] = []

        with self._uow:
            for row in parsed:
                hk = self._ctx.get_household_by_code(row.ma_ho_khau)
                if hk is None:
                    errors.append(
                        BillingImportError(
                            row.row_number, "ma_ho_khau", f"Không thấy hộ khẩu {row.ma_ho_khau}."
                        )
                    )
                    continue
                resolved.append((hk.id, row.so_tien_ton_no_vnd, row.ngay_chot_so))

            if dry_run or errors or not resolved:
                return {
                    "dry_run": dry_run,
                    "committed": False,
                    "total_rows": len(parsed) + len(row_errors),
                    "imported_count": len(resolved) if not errors else 0,
                    "errors": [
                        {"row_number": e.row_number, "field": e.field, "message": e.message}
                        for e in errors
                    ],
                }

            kt = next(
                (k for k in self._khoan_thu.list_all() if k.ten_khoan_thu == "Công nợ tồn đầu kỳ"),
                None,
            )
            if kt is None:
                kt = KhoanThuORM(
                    ten_khoan_thu="Công nợ tồn đầu kỳ",
                    loai="BAT_BUOC",
                    cach_tinh="CO_DINH",
                    don_gia_mac_dinh=0,
                    don_vi="VNĐ",
                    is_active=True,
                )
                self._khoan_thu.add(kt)
                self._ctx.flush()

            cutoff_date = resolved[0][2]
            dot = DotThuORM(
                ten_dot="Công nợ tồn đầu kỳ trước Go-live",
                ky_thang=cutoff_date.strftime("%Y-%m"),
                ngay_bat_dau=cutoff_date,
                han_nop=cutoff_date,
                trang_thai="DANG_THU",
            )
            self._dot_thu.add(dot)
            self._ctx.flush()
            self._dot_thu.add_dot_item(
                DotThuKhoanThuORM(dot_thu_id=dot.id, khoan_thu_id=kt.id, don_gia_ap_dung=0)
            )

            for hk_id, amt, _d in resolved:
                self._cong_no.add(
                    CongNoHoKhauORM(
                        dot_thu_id=dot.id,
                        ho_khau_id=hk_id,
                        khoan_thu_id=kt.id,
                        so_tien_phai_nop=amt,
                        so_tien_da_nop=0,
                        trang_thai="CHUA_NOP",
                    )
                )

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="IMPORT",
                doi_tuong=f"DOT_THU:{dot.id}",
                du_lieu_thay_doi={"opening_debts": len(resolved)},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return {
                "dry_run": False,
                "committed": True,
                "total_rows": len(parsed),
                "imported_count": len(resolved),
                "errors": [],
            }
