from dataclasses import dataclass

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def safe_excel_text(value: str | None) -> str:
    """Neutralize spreadsheet formula injection (CWE-1236) for exported text cells."""
    if not value:
        return ""
    text = str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


@dataclass(frozen=True)
class BillingReportRow:
    ten_dot: str
    ma_can_ho: str
    ma_ho_khau: str
    ten_khoan_thu: str
    so_tien_phai_nop: int
    so_tien_da_nop: int
    con_lai: int
    trang_thai: str


@dataclass(frozen=True)
class ResidentReportRow:
    ma_can_ho: str
    ma_ho_khau: str
    ho_ten: str
    ngay_sinh: str
    gioi_tinh: str
    quan_he_chu_ho: str
    trang_thai: str
    so_cccd_masked: str
