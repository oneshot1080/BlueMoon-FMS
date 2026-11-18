"""Pydantic request/response schemas and shared mappers for billing inbound routes."""

from datetime import date, datetime

from fastapi import Request
from pydantic import BaseModel, Field

from app.modules.billing.application.use_cases import BillingUseCases
from app.modules.billing.domain.entities import BillingPeriod, FeeType, PriceTierRecord
from app.modules.identity.adapters.inbound.dependencies import get_container


def build_billing_use_cases(request: Request) -> BillingUseCases:
    """Resolve BillingUseCases from the request's DI container."""
    return get_container(request).build_billing_use_cases()


class PriceTierDTO(BaseModel):
    id: int | None = None
    doi_tuong: str | None = None
    bac_tu: int = 0
    bac_den: int | None = None
    don_gia: int = Field(ge=0)


class KhoanThuDTO(BaseModel):
    id: int
    ten_khoan_thu: str
    loai: str
    cach_tinh: str
    loai_dich_vu: str | None
    don_gia_mac_dinh: int
    don_vi: str | None
    is_active: bool
    tiers: list[PriceTierDTO]


class CreateKhoanThuRequest(BaseModel):
    ten_khoan_thu: str = Field(min_length=2, max_length=120)
    loai: str
    cach_tinh: str
    loai_dich_vu: str | None = None
    don_gia_mac_dinh: int = Field(default=0, ge=0)
    don_vi: str | None = None
    tiers: list[PriceTierDTO] = Field(default_factory=list)


class UpdateKhoanThuRequest(BaseModel):
    ten_khoan_thu: str | None = Field(default=None, min_length=2, max_length=120)
    don_gia_mac_dinh: int | None = Field(default=None, ge=0)
    don_vi: str | None = None
    is_active: bool | None = None
    tiers: list[PriceTierDTO] | None = None


class DotThuDTO(BaseModel):
    id: int
    ten_dot: str
    ky_thang: str | None
    ngay_bat_dau: date
    han_nop: date
    trang_thai: str


class CreateDotThuRequest(BaseModel):
    ten_dot: str = Field(min_length=2, max_length=120)
    ky_thang: str | None = None
    ngay_bat_dau: date
    han_nop: date
    khoan_thu_ids: list[int] = Field(min_length=1)


class DotThuCreateResponse(BaseModel):
    dot_thu: DotThuDTO
    created_debts: int


class DotThuItemSnapshotDTO(BaseModel):
    khoan_thu_id: int
    ten_khoan_thu: str
    loai: str
    cach_tinh: str
    don_gia_ap_dung: int
    bang_gia_snapshot: list[dict[str, object]] | dict[str, object] | None


class DotThuCongNoRowDTO(BaseModel):
    cong_no_id: int
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    khoan_thu_id: int
    ten_khoan_thu: str
    so_tien_phai_nop: int
    so_tien_da_nop: int
    con_lai: int
    trang_thai: str


class DotThuDetailDTO(BaseModel):
    dot_thu: DotThuDTO
    items: list[DotThuItemSnapshotDTO]
    debts: list[DotThuCongNoRowDTO]


class HouseholdDebtLineDTO(BaseModel):
    cong_no_id: int
    dot_thu_id: int
    ten_dot: str
    dot_trang_thai: str
    khoan_thu_id: int
    ten_khoan_thu: str
    so_tien_phai_nop: int
    so_tien_da_nop: int
    con_lai: int
    trang_thai: str


class VoluntaryOptionDTO(BaseModel):
    khoan_thu_id: int
    ten_khoan_thu: str
    don_vi: str | None


class HouseholdDebtSummaryDTO(BaseModel):
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    ten_chu_ho: str | None
    target_dot_thu_id: int | None
    total_remaining: int
    current_debts: list[HouseholdDebtLineDTO]
    previous_debts: list[HouseholdDebtLineDTO]
    voluntary_items: list[VoluntaryOptionDTO]


class VoluntaryContributionRequest(BaseModel):
    khoan_thu_id: int
    so_tien: int = Field(gt=0)


class CreatePhieuThuRequest(BaseModel):
    dot_thu_id: int
    ho_khau_id: int
    so_tien_nop_bat_buoc: int = Field(default=0, ge=0)
    hinh_thuc_nop: str
    voluntary_items: list[VoluntaryContributionRequest] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=64)


class PhieuThuSummaryDTO(BaseModel):
    id: int
    ma_phieu_thu: str
    dot_thu_id: int
    ten_dot: str
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    tong_tien_nop: int
    hinh_thuc_nop: str
    ngay_nop: datetime
    trang_thai: str
    ly_do_huy: str | None


class PhieuThuListResponse(BaseModel):
    items: list[PhieuThuSummaryDTO]
    total: int
    page: int
    page_size: int


class PhieuThuLineDTO(BaseModel):
    id: int
    cong_no_id: int | None
    khoan_thu_id: int
    ten_khoan_thu: str
    loai: str
    so_tien_phan_bo: int


class PhieuThuDetailDTO(BaseModel):
    id: int
    ma_phieu_thu: str
    dot_thu_id: int
    ten_dot: str
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    ten_chu_ho: str | None
    nguoi_thu_ten: str | None
    tong_tien_nop: int
    hinh_thuc_nop: str
    ngay_nop: datetime
    trang_thai: str
    ly_do_huy: str | None
    chi_tiet: list[PhieuThuLineDTO]


class CancelPhieuThuRequest(BaseModel):
    ly_do_huy: str = Field(min_length=3, max_length=255)


class PhuongTienDTO(BaseModel):
    id: int
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    loai_xe: str
    bien_so: str
    ngay_bat_dau: date
    trang_thai: str


class CreatePhuongTienRequest(BaseModel):
    ho_khau_id: int
    loai_xe: str
    bien_so: str = Field(min_length=4, max_length=20)
    ngay_bat_dau: date


class ChiSoDichVuDTO(BaseModel):
    id: int
    can_ho_id: int
    ma_can_ho: str
    ky_thang: str
    loai_dich_vu: str
    chi_so_cu: int
    chi_so_moi: int
    tieu_thu: int
    ghi_chu_goi: str | None


class UpsertChiSoRequest(BaseModel):
    can_ho_id: int
    ky_thang: str
    loai_dich_vu: str
    chi_so_cu: int = Field(ge=0)
    chi_so_moi: int = Field(ge=0)
    ghi_chu_goi: str | None = None


class BillingImportErrorDTO(BaseModel):
    row_number: int
    field: str
    message: str


class BillingImportResponse(BaseModel):
    dry_run: bool
    committed: bool
    total_rows: int
    imported_count: int
    errors: list[BillingImportErrorDTO]


def to_khoan_thu_dto(kt: FeeType, tiers: list[PriceTierRecord]) -> KhoanThuDTO:
    """Convert FeeType and its price tiers into an API response DTO."""
    return KhoanThuDTO(
        id=kt.id,
        ten_khoan_thu=kt.ten_khoan_thu,
        loai=kt.loai,
        cach_tinh=kt.cach_tinh,
        loai_dich_vu=kt.loai_dich_vu,
        don_gia_mac_dinh=kt.don_gia_mac_dinh,
        don_vi=kt.don_vi,
        is_active=kt.is_active,
        tiers=[
            PriceTierDTO(
                id=t.id,
                doi_tuong=t.doi_tuong,
                bac_tu=t.bac_tu,
                bac_den=t.bac_den,
                don_gia=t.don_gia,
            )
            for t in tiers
        ],
    )


def to_dot_thu_dto(dt: BillingPeriod) -> DotThuDTO:
    """Convert a BillingPeriod domain entity into an API response DTO."""
    return DotThuDTO(
        id=dt.id,
        ten_dot=dt.ten_dot,
        ky_thang=dt.ky_thang,
        ngay_bat_dau=dt.ngay_bat_dau,
        han_nop=dt.han_nop,
        trang_thai=dt.trang_thai,
    )
