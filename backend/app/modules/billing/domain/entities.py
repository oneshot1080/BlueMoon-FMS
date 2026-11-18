"""Pure Python domain entities for the billing bounded context."""

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


@dataclass
class FeeType:
    id: int
    ten_khoan_thu: str
    loai: str
    cach_tinh: str
    loai_dich_vu: str | None
    don_gia_mac_dinh: int
    don_vi: str | None
    is_active: bool


@dataclass
class PriceTierRecord:
    id: int
    khoan_thu_id: int
    doi_tuong: str | None
    bac_tu: int
    bac_den: int | None
    don_gia: int


@dataclass
class BillingPeriod:
    id: int
    ten_dot: str
    ky_thang: str | None
    ngay_bat_dau: date
    han_nop: date
    trang_thai: str


@dataclass
class PeriodFeeSnapshot:
    dot_thu_id: int
    khoan_thu_id: int
    don_gia_ap_dung: int
    bang_gia_snapshot: dict[str, object] | list[dict[str, object]] | None


@dataclass
class HouseholdDebt:
    id: int
    dot_thu_id: int
    ho_khau_id: int
    khoan_thu_id: int
    so_tien_phai_nop: int
    so_tien_da_nop: int
    trang_thai: str


@dataclass
class Receipt:
    id: int
    ma_phieu_thu: str
    dot_thu_id: int
    ho_khau_id: int
    tong_tien_nop: int
    hinh_thuc_nop: str
    ngay_nop: datetime
    nguoi_thu_id: uuid.UUID
    trang_thai: str
    ly_do_huy: str | None
    phieu_goc_id: int | None
    idempotency_key: str | None


@dataclass
class ReceiptLine:
    id: int
    phieu_thu_id: int
    cong_no_id: int | None
    khoan_thu_id: int
    so_tien_phan_bo: int


@dataclass
class MeterReading:
    id: int
    can_ho_id: int
    ky_thang: str
    loai_dich_vu: str
    chi_so_cu: int
    chi_so_moi: int
    ghi_chu_goi: str | None


@dataclass(frozen=True)
class ApartmentRef:
    """Billing-context projection of an apartment needed for fee calculation and display."""

    id: int
    ma_can_ho: str
    dien_tich_m2: Decimal


@dataclass(frozen=True)
class HouseholdRef:
    """Billing-context projection of a household needed for billing and receipts."""

    id: int
    ma_ho_khau: str
    can_ho_id: int
    trang_thai: str


@dataclass
class Vehicle:
    id: int
    ho_khau_id: int
    loai_xe: str
    bien_so: str
    ngay_bat_dau: date
    trang_thai: str
