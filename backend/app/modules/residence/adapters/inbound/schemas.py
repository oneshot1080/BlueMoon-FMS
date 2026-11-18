"""Pydantic request/response schemas and dependency helpers for residence inbound routes."""

from datetime import date, datetime
from decimal import Decimal

from fastapi import Request
from pydantic import BaseModel, Field

from app.modules.identity.adapters.inbound.dependencies import get_container
from app.modules.residence.application.use_cases import ResidenceUseCases


def build_residence_use_cases(request: Request) -> ResidenceUseCases:
    """Resolve ResidenceUseCases from the request's DI container."""
    return get_container(request).build_residence_use_cases()


class CanHoDTO(BaseModel):
    id: int
    ma_can_ho: str
    tang: int
    dien_tich_m2: float
    trang_thai: str


class CreateCanHoRequest(BaseModel):
    ma_can_ho: str = Field(min_length=2, max_length=20)
    tang: int = Field(gt=0)
    dien_tich_m2: Decimal = Field(gt=0)


class ChuHoCreateInput(BaseModel):
    ho_ten: str = Field(min_length=2, max_length=100)
    ngay_sinh: date
    gioi_tinh: str
    so_cccd: str | None = None
    email_lien_he: str | None = None


class CreateHoKhauRequest(BaseModel):
    can_ho_id: int
    ngay_lap: date
    ghi_chu: str | None = None
    chu_ho: ChuHoCreateInput


class UpdateHoKhauRequest(BaseModel):
    ghi_chu: str | None = None


class ChangeChuHoRequest(BaseModel):
    new_chu_ho_id: int
    ly_do: str | None = None


class SplitHoKhauRequest(BaseModel):
    target_can_ho_id: int
    member_ids: list[int]
    new_chu_ho_id: int
    ngay_lap: date


class HoKhauSummaryDTO(BaseModel):
    id: int
    ma_ho_khau: str
    can_ho_id: int
    ma_can_ho: str
    dien_tich_m2: float
    chu_ho_id: int | None
    ten_chu_ho: str | None
    ngay_lap: date
    trang_thai: str
    ghi_chu: str | None


class HoKhauListResponse(BaseModel):
    items: list[HoKhauSummaryDTO]
    total: int
    page: int
    page_size: int


class NhanKhauMemberDTO(BaseModel):
    id: int
    ho_ten: str
    ngay_sinh: date
    gioi_tinh: str
    so_cccd: str | None
    quan_he_chu_ho: str | None
    email_lien_he: str | None
    trang_thai: str


class LichSuHoKhauDTO(BaseModel):
    id: int
    loai_bien_dong: str
    noi_dung: str
    thoi_diem: datetime


class HoKhauDetailDTO(BaseModel):
    id: int
    ma_ho_khau: str
    can_ho: CanHoDTO
    chu_ho_id: int | None
    ngay_lap: date
    trang_thai: str
    ghi_chu: str | None
    nhan_khau: list[NhanKhauMemberDTO]
    lich_su: list[LichSuHoKhauDTO]


class NhanKhauSummaryDTO(BaseModel):
    id: int
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    ho_ten: str
    ngay_sinh: date
    gioi_tinh: str
    so_cccd: str | None
    quan_he_chu_ho: str | None
    email_lien_he: str | None
    trang_thai: str
    is_chu_ho: bool


class NhanKhauListResponse(BaseModel):
    items: list[NhanKhauSummaryDTO]
    total: int
    page: int
    page_size: int


class CreateNhanKhauRequest(BaseModel):
    ho_khau_id: int
    ho_ten: str = Field(min_length=2, max_length=100)
    ngay_sinh: date
    gioi_tinh: str
    so_cccd: str | None = None
    quan_he_chu_ho: str | None = "Thành viên"
    email_lien_he: str | None = None
    trang_thai: str = "THUONG_TRU"


class UpdateNhanKhauRequest(BaseModel):
    ho_ten: str | None = Field(default=None, min_length=2, max_length=100)
    ngay_sinh: date | None = None
    gioi_tinh: str | None = None
    so_cccd: str | None = None
    update_cccd: bool = False
    quan_he_chu_ho: str | None = None
    email_lien_he: str | None = None
    trang_thai: str | None = None
    ly_do: str | None = None


class ImportRowErrorDTO(BaseModel):
    row_number: int
    field: str
    message: str


class ImportResidentsResponse(BaseModel):
    dry_run: bool
    committed: bool
    total_rows: int
    valid_rows: int
    created_apartments: int
    created_households: int
    created_residents: int
    errors: list[ImportRowErrorDTO]


class TamTruTamVangDTO(BaseModel):
    id: int
    nhan_khau_id: int | None
    can_ho_id: int
    ma_can_ho: str
    ho_ten_khach: str
    so_cccd_khach: str | None
    loai: str
    tu_ngay: date
    den_ngay: date
    ly_do: str | None
    trang_thai: str


class TamTruTamVangListResponse(BaseModel):
    items: list[TamTruTamVangDTO]
    total: int
    page: int
    page_size: int


class CreateTamTruTamVangRequest(BaseModel):
    loai: str
    can_ho_id: int | None = None
    nhan_khau_id: int | None = None
    ho_ten_khach: str | None = None
    so_cccd_khach: str | None = None
    tu_ngay: date
    den_ngay: date
    ly_do: str | None = None
    create_nhan_khau: bool = False
    ngay_sinh_khach: date | None = None
    gioi_tinh_khach: str | None = None


class UpdateTamTruTamVangRequest(BaseModel):
    den_ngay: date | None = None
    ly_do: str | None = None
    trang_thai: str | None = None


class ResidentDemographicsDTO(BaseModel):
    active_total: int
    by_status: dict[str, int]
    by_gender: dict[str, int]
    by_age_group: dict[str, int]
    total_apartments: int
    occupied_apartments: int
    active_households: int
    active_temp_residence: int
    active_temp_absence: int
    expiring_soon_temp: int
