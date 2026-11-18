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


def _parse_single_residence_row(
    row_num: int,
    values: tuple[object, ...],
    col_idx: dict[str, int],
    seen_cccd_rows: dict[str, int],
) -> tuple[ParsedResidenceRow | None, list[ImportRowError]]:
    def cell(col: str) -> object:
        idx = col_idx[col]
        return values[idx] if idx < len(values) else None

    errors: list[ImportRowError] = []
    ma_can_ho = str(cell("ma_can_ho") or "").strip().upper()
    if len(ma_can_ho) < 2:
        errors.append(ImportRowError(row_num, "ma_can_ho", "Mã căn hộ không hợp lệ."))

    tang, dien_tich = _parse_apt_metrics(row_num, cell("tang"), cell("dien_tich_m2"), errors)
    ngay_lap = _parse_date_safe(row_num, cell("ngay_lap"), "ngay_lap", errors, max_today=False)
    ho_ten = str(cell("ho_ten") or "").strip()
    if len(ho_ten) < 2:
        errors.append(ImportRowError(row_num, "ho_ten", "Họ tên phải có ít nhất 2 ký tự."))

    ngay_sinh = _parse_date_safe(row_num, cell("ngay_sinh"), "ngay_sinh", errors, max_today=True)
    gioi_tinh = str(cell("gioi_tinh") or "").strip().upper()
    if gioi_tinh not in VALID_GENDERS:
        errors.append(ImportRowError(row_num, "gioi_tinh", "Giới tính phải là NAM, NU hoặc KHAC."))

    so_cccd = _parse_unique_cccd(row_num, cell("so_cccd"), seen_cccd_rows, errors)
    trang_thai = str(cell("trang_thai") or "THUONG_TRU").strip().upper()
    if trang_thai not in ACTIVE_RESIDENT_STATUSES:
        errors.append(
            ImportRowError(
                row_num,
                "trang_thai",
                "Trạng thái đầu kỳ phải thuộc THUONG_TRU, TAM_TRU hoặc TAM_VANG.",
            )
        )

    if errors:
        return None, errors
    return (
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
            quan_he_chu_ho=str(cell("quan_he_chu_ho") or "Thành viên").strip(),
            email_lien_he=str(cell("email_lien_he") or "").strip() or None,
            trang_thai=trang_thai,
        ),
        [],
    )


def _parse_apt_metrics(
    row_num: int, raw_tang: object, raw_area: object, errors: list[ImportRowError]
) -> tuple[int, Decimal]:
    tang = 0
    try:
        tang = int(raw_tang)  # type: ignore[arg-type]
        if tang <= 0:
            raise ValueError
    except (TypeError, ValueError):
        errors.append(ImportRowError(row_num, "tang", "Số tầng phải là số nguyên > 0."))
    dien_tich = Decimal("0")
    try:
        dien_tich = Decimal(str(raw_area).strip())
        if dien_tich <= 0:
            raise ValueError
    except (InvalidOperation, TypeError, ValueError):
        errors.append(ImportRowError(row_num, "dien_tich_m2", "Diện tích (m2) phải > 0."))
    return tang, dien_tich


def _parse_date_safe(
    row_num: int, raw: object, field: str, errors: list[ImportRowError], *, max_today: bool
) -> date:
    try:
        parsed_d = _parse_date_cell(raw, field)
        if max_today and parsed_d > date.today():
            raise ValueError("Ngày sinh không được ở tương lai.")
        return parsed_d
    except ValueError as exc:
        errors.append(ImportRowError(row_num, field, str(exc)))
        return date.today()


def _parse_unique_cccd(
    row_num: int, raw: object, seen_cccd_rows: dict[str, int], errors: list[ImportRowError]
) -> str | None:
    try:
        so_cccd = _normalize_cccd_cell(raw)
    except ValidationError as exc:
        errors.append(ImportRowError(row_num, "so_cccd", str(exc)))
        return None
    if so_cccd and so_cccd in seen_cccd_rows:
        errors.append(
            ImportRowError(
                row_num,
                "so_cccd",
                f"Trùng CCCD với dòng {seen_cccd_rows[so_cccd]} trong cùng tệp.",
            )
        )
        return None
    if so_cccd:
        seen_cccd_rows[so_cccd] = row_num
    return so_cccd


def validate_residence_rows(
    col_idx: dict[str, int],
    raw_rows: list[tuple[int, tuple[object, ...]]],
) -> tuple[list[ParsedResidenceRow], list[ImportRowError]]:
    """Validate extracted UC05/UC20 Căn hộ – Hộ khẩu – Nhân khẩu rows using pure domain rules."""
    parsed: list[ParsedResidenceRow] = []
    errors: list[ImportRowError] = []
    seen_cccd_rows: dict[str, int] = {}
    for row_num, values in raw_rows:
        row, row_errors = _parse_single_residence_row(row_num, values, col_idx, seen_cccd_rows)
        if row is not None:
            parsed.append(row)
        errors.extend(row_errors)
    return parsed, errors
