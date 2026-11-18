from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.modules.residence.domain.rules import (
    ACTIVE_RESIDENT_STATUSES,
    VALID_GENDERS,
    validate_cccd_format,
)
from app.shared.domain.exceptions import ValidationError

RESIDENCE_IMPORT_HEADERS = [
    "ma_can_ho",
    "tang",
    "dien_tich_m2",
    "ngay_lap",
    "ho_ten",
    "ngay_sinh",
    "gioi_tinh",
    "so_cccd",
    "quan_he_chu_ho",
    "email_lien_he",
    "trang_thai",
]

VEHICLE_TEMPLATE_HEADERS = [
    "ma_can_ho",
    "loai_xe",
    "bien_so",
    "ngay_bat_dau",
    "ghi_chu",
]

OPENING_DEBT_TEMPLATE_HEADERS = [
    "ma_can_ho",
    "ma_ho_khau",
    "ten_chu_ho",
    "so_tien_ton_no_vnd",
    "ngay_chot_so",
    "dien_giai",
]

TEMPLATE_FILENAMES = {
    "residence": "01_CanHo_HoKhau_NhanKhau.xlsx",
    "vehicle": "02_PhuongTien.xlsx",
    "opening_debt": "03_CongNo_TonDauKy.xlsx",
}


@dataclass(frozen=True)
class ParsedResidenceRow:
    row_number: int
    ma_can_ho: str
    tang: int
    dien_tich_m2: Decimal
    ngay_lap: date
    ho_ten: str
    ngay_sinh: date
    gioi_tinh: str
    so_cccd: str | None
    quan_he_chu_ho: str
    email_lien_he: str | None
    trang_thai: str


@dataclass(frozen=True)
class ImportRowError:
    row_number: int
    field: str
    message: str


def _parse_date_cell(raw: object, field: str) -> date:
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw or "").strip()
    if not text:
        raise ValueError(f"Thiếu ngày cho cột {field}.")
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Định dạng ngày '{text}' ở cột {field} phải là dd/MM/yyyy hoặc yyyy-MM-dd.")


def _normalize_cccd_cell(raw: object) -> str | None:
    if raw is None:
        return None
    if isinstance(raw, float) and raw.is_integer():
        text = str(int(raw))
    else:
        text = str(raw).strip()
    if not text:
        return None
    return validate_cccd_format(text)


def validate_residence_rows(
    col_idx: dict[str, int],
    raw_rows: list[tuple[int, tuple[object, ...]]],
) -> tuple[list[ParsedResidenceRow], list[ImportRowError]]:
    """Validate extracted UC05/UC20 Căn hộ – Hộ khẩu – Nhân khẩu rows using pure domain rules."""
    parsed: list[ParsedResidenceRow] = []
    errors: list[ImportRowError] = []
    seen_cccd_rows: dict[str, int] = {}

    for row_num, values in raw_rows:

        def cell(col: str, row_vals: tuple[object, ...] = values) -> object:
            idx = col_idx[col]
            return row_vals[idx] if idx < len(row_vals) else None

        row_err = False
        ma_can_ho = str(cell("ma_can_ho") or "").strip().upper()
        if len(ma_can_ho) < 2:
            errors.append(ImportRowError(row_num, "ma_can_ho", "Mã căn hộ không hợp lệ."))
            row_err = True

        tang = 0
        try:
            tang = int(cell("tang"))  # type: ignore[arg-type]
            if tang <= 0:
                raise ValueError
        except (TypeError, ValueError):
            errors.append(ImportRowError(row_num, "tang", "Số tầng phải là số nguyên > 0."))
            row_err = True

        dien_tich = Decimal("0")
        try:
            dien_tich = Decimal(str(cell("dien_tich_m2")).strip())
            if dien_tich <= 0:
                raise ValueError
        except (InvalidOperation, TypeError, ValueError):
            errors.append(ImportRowError(row_num, "dien_tich_m2", "Diện tích (m2) phải > 0."))
            row_err = True

        ngay_lap = date.today()
        try:
            ngay_lap = _parse_date_cell(cell("ngay_lap"), "ngay_lap")
        except ValueError as exc:
            errors.append(ImportRowError(row_num, "ngay_lap", str(exc)))
            row_err = True

        ho_ten = str(cell("ho_ten") or "").strip()
        if len(ho_ten) < 2:
            errors.append(ImportRowError(row_num, "ho_ten", "Họ tên phải có ít nhất 2 ký tự."))
            row_err = True

        ngay_sinh = date.today()
        try:
            ngay_sinh = _parse_date_cell(cell("ngay_sinh"), "ngay_sinh")
            if ngay_sinh > date.today():
                raise ValueError("Ngày sinh không được ở tương lai.")
        except ValueError as exc:
            errors.append(ImportRowError(row_num, "ngay_sinh", str(exc)))
            row_err = True

        gioi_tinh = str(cell("gioi_tinh") or "").strip().upper()
        if gioi_tinh not in VALID_GENDERS:
            errors.append(
                ImportRowError(row_num, "gioi_tinh", "Giới tính phải là NAM, NU hoặc KHAC.")
            )
            row_err = True

        so_cccd: str | None = None
        try:
            so_cccd = _normalize_cccd_cell(cell("so_cccd"))
            if so_cccd:
                if so_cccd in seen_cccd_rows:
                    errors.append(
                        ImportRowError(
                            row_num,
                            "so_cccd",
                            f"Trùng CCCD với dòng {seen_cccd_rows[so_cccd]} trong cùng tệp.",
                        )
                    )
                    row_err = True
                else:
                    seen_cccd_rows[so_cccd] = row_num
        except ValidationError as exc:
            errors.append(ImportRowError(row_num, "so_cccd", str(exc)))
            row_err = True

        trang_thai = str(cell("trang_thai") or "THUONG_TRU").strip().upper()
        if trang_thai not in ACTIVE_RESIDENT_STATUSES:
            errors.append(
                ImportRowError(
                    row_num,
                    "trang_thai",
                    "Trạng thái đầu kỳ phải thuộc THUONG_TRU, TAM_TRU hoặc TAM_VANG.",
                )
            )
            row_err = True

        quan_he = str(cell("quan_he_chu_ho") or "Thành viên").strip()
        email_raw = str(cell("email_lien_he") or "").strip() or None

        if not row_err:
            parsed.append(
                ParsedResidenceRow(
                    row_number=row_num,
                    ma_can_ho=ma_can_ho,
                    tang=tang,
                    dien_tich_m2=dien_tich,
                    ngay_lap=ngay_lap,
                    ho_ten=ho_ten,
                    ngay_sinh=ngay_sinh,
                    gioi_tinh=gioi_tinh,
                    so_cccd=so_cccd,
                    quan_he_chu_ho=quan_he,
                    email_lien_he=email_raw,
                    trang_thai=trang_thai,
                )
            )

    return parsed, errors
