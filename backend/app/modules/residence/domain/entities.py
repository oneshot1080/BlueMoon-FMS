import uuid
from dataclasses import dataclass
from datetime import date, datetime


@dataclass
class Apartment:
    id: int
    ma_can_ho: str
    tang: int
    dien_tich_m2: float
    trang_thai: str


@dataclass
class Household:
    id: int
    ma_ho_khau: str
    can_ho_id: int
    chu_ho_id: int | None
    ngay_lap: date
    trang_thai: str
    ghi_chu: str | None = None


@dataclass(frozen=True)
class HouseholdHistory:
    id: int
    ho_khau_id: int
    loai_bien_dong: str
    noi_dung: str
    nguoi_thuc_hien_id: uuid.UUID
    thoi_diem: datetime


@dataclass
class Resident:
    id: int
    ho_khau_id: int
    ho_ten: str
    ngay_sinh: date
    gioi_tinh: str
    so_cccd_enc: str | None
    so_cccd_hmac: str | None
    so_cccd_last4: str | None
    quan_he_chu_ho: str | None
    email_lien_he: str | None
    trang_thai: str


@dataclass
class TempResidenceRecord:
    id: int
    nhan_khau_id: int | None
    can_ho_id: int
    ho_ten_khach: str
    so_cccd_khach_enc: str | None
    so_cccd_khach_last4: str | None
    loai: str
    tu_ngay: date
    den_ngay: date
    ly_do: str | None
    trang_thai: str
