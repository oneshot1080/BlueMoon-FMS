import re
from dataclasses import dataclass
from datetime import date, datetime
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.shared.domain.exceptions import ValidationError

VALID_VEHICLE_TYPES = frozenset({"XE_MAY", "O_TO", "XE_DIEN"})
VALID_METER_SERVICES = frozenset({"DIEN", "NUOC", "INTERNET"})
_KY_THANG_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


@dataclass(frozen=True)
class BillingImportError:
    row_number: int
    field: str
    message: str


@dataclass(frozen=True)
class ParsedVehicleRow:
    row_number: int
    ma_can_ho: str
    loai_xe: str
    bien_so: str
    ngay_bat_dau: date


@dataclass(frozen=True)
class ParsedMeterRow:
    row_number: int
    ma_can_ho: str
    ky_thang: str
    loai_dich_vu: str
    chi_so_cu: int
    chi_so_moi: int
    ghi_chu_goi: str | None


@dataclass(frozen=True)
class ParsedOpeningDebtRow:
    row_number: int
    ma_can_ho: str
    ma_ho_khau: str
    so_tien_ton_no_vnd: int
    ngay_chot_so: date
    dien_giai: str | None


def _open_sheet(file_bytes: bytes, required_headers: list[str]):  # type: ignore[no-untyped-def]
    try:
        wb = load_workbook(filename=BytesIO(file_bytes), data_only=True)
    except Exception as exc:
        raise ValidationError(f"Không thể đọc tệp Excel (.xlsx): {exc}") from exc
    ws = wb["Du_lieu"] if "Du_lieu" in wb.sheetnames else wb.active
    if ws is None:
        raise ValidationError("Tệp Excel không có sheet dữ liệu hợp lệ.")
    headers = [
        str(c or "").strip() for c in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    ]
    missing = [h for h in required_headers if h not in headers]
    if missing:
        raise ValidationError(f"Thiếu cột bắt buộc trong Excel: {', '.join(missing)}.")
    return ws, {h: headers.index(h) for h in required_headers}


def _parse_date(raw: object, field: str) -> date:
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw or "").strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Ngày không hợp lệ ở cột {field}: '{text}'.")


def parse_vehicles_excel(
    file_bytes: bytes,
) -> tuple[list[ParsedVehicleRow], list[BillingImportError]]:
    """Parse and validate UC11/UC20 vehicle Excel sheet."""
    ws, idx = _open_sheet(file_bytes, ["ma_can_ho", "loai_xe", "bien_so", "ngay_bat_dau"])
    rows: list[ParsedVehicleRow] = []
    errors: list[BillingImportError] = []
    seen_plates: dict[str, int] = {}

    for row_num, vals in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not vals or all(v is None or str(v).strip() == "" for v in vals):
            continue
        err = False
        apt = str(vals[idx["ma_can_ho"]] or "").strip().upper()
        loai = str(vals[idx["loai_xe"]] or "").strip().upper()
        plate = str(vals[idx["bien_so"]] or "").strip().upper()
        if len(apt) < 2:
            errors.append(BillingImportError(row_num, "ma_can_ho", "Thiếu mã căn hộ."))
            err = True
        if loai not in VALID_VEHICLE_TYPES:
            errors.append(
                BillingImportError(row_num, "loai_xe", "Loại xe phải là XE_MAY, O_TO hoặc XE_DIEN.")
            )
            err = True
        if len(plate) < 4:
            errors.append(BillingImportError(row_num, "bien_so", "Biển số xe không hợp lệ."))
            err = True
        elif plate in seen_plates:
            errors.append(
                BillingImportError(
                    row_num, "bien_so", f"Trùng biển số với dòng {seen_plates[plate]}."
                )
            )
            err = True
        else:
            seen_plates[plate] = row_num
        start_d = date.today()
        try:
            start_d = _parse_date(vals[idx["ngay_bat_dau"]], "ngay_bat_dau")
        except ValueError as exc:
            errors.append(BillingImportError(row_num, "ngay_bat_dau", str(exc)))
            err = True
        if not err:
            rows.append(ParsedVehicleRow(row_num, apt, loai, plate, start_d))
    return rows, errors


def parse_meter_readings_excel(
    file_bytes: bytes,
) -> tuple[list[ParsedMeterRow], list[BillingImportError]]:
    """Parse and validate UC12 utility meter Excel sheet (DIEN, NUOC, INTERNET)."""
    req = ["ma_can_ho", "ky_thang", "loai_dich_vu", "chi_so_cu", "chi_so_moi"]
    ws, idx = _open_sheet(file_bytes, req)
    all_headers = [
        str(c or "").strip() for c in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    ]
    note_idx = all_headers.index("ghi_chu_goi") if "ghi_chu_goi" in all_headers else None

    rows: list[ParsedMeterRow] = []
    errors: list[BillingImportError] = []

    for row_num, vals in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not vals or all(v is None or str(v).strip() == "" for v in vals):
            continue
        err = False
        apt = str(vals[idx["ma_can_ho"]] or "").strip().upper()
        ky = str(vals[idx["ky_thang"]] or "").strip()
        svc = str(vals[idx["loai_dich_vu"]] or "").strip().upper()
        if len(apt) < 2:
            errors.append(BillingImportError(row_num, "ma_can_ho", "Thiếu mã căn hộ."))
            err = True
        if not _KY_THANG_RE.match(ky):
            errors.append(BillingImportError(row_num, "ky_thang", "Kỳ tháng phải có dạng YYYY-MM."))
            err = True
        if svc not in VALID_METER_SERVICES:
            errors.append(
                BillingImportError(
                    row_num, "loai_dich_vu", "Dịch vụ phải là DIEN, NUOC hoặc INTERNET."
                )
            )
            err = True
        cu = 0
        moi = 0
        try:
            cu = int(vals[idx["chi_so_cu"]])  # type: ignore[arg-type]
            moi = int(vals[idx["chi_so_moi"]])  # type: ignore[arg-type]
            if cu < 0 or moi < cu:
                raise ValueError
        except (TypeError, ValueError):
            errors.append(
                BillingImportError(
                    row_num, "chi_so_moi", "Chỉ số cũ >= 0 và chỉ số mới >= chỉ số cũ."
                )
            )
            err = True
        note = (
            str(vals[note_idx] or "").strip()
            if note_idx is not None and note_idx < len(vals)
            else ""
        )
        if not err:
            rows.append(ParsedMeterRow(row_num, apt, ky, svc, cu, moi, note or None))
    return rows, errors


def parse_opening_debt_excel(
    file_bytes: bytes,
) -> tuple[list[ParsedOpeningDebtRow], list[BillingImportError]]:
    """Parse and validate UC20 opening debt migration Excel sheet."""
    req = ["ma_can_ho", "ma_ho_khau", "so_tien_ton_no_vnd", "ngay_chot_so"]
    ws, idx = _open_sheet(file_bytes, req)
    all_headers = [
        str(c or "").strip() for c in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    ]
    note_idx = all_headers.index("dien_giai") if "dien_giai" in all_headers else None

    rows: list[ParsedOpeningDebtRow] = []
    errors: list[BillingImportError] = []
    for row_num, vals in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not vals or all(v is None or str(v).strip() == "" for v in vals):
            continue
        err = False
        apt = str(vals[idx["ma_can_ho"]] or "").strip().upper()
        hk = str(vals[idx["ma_ho_khau"]] or "").strip().upper()
        amt = 0
        try:
            amt = int(float(vals[idx["so_tien_ton_no_vnd"]]))  # type: ignore[arg-type]
            if amt < 0:
                raise ValueError
        except (TypeError, ValueError):
            errors.append(
                BillingImportError(row_num, "so_tien_ton_no_vnd", "Số tiền tồn nợ phải >= 0.")
            )
            err = True
        d = date.today()
        try:
            d = _parse_date(vals[idx["ngay_chot_so"]], "ngay_chot_so")
        except ValueError as exc:
            errors.append(BillingImportError(row_num, "ngay_chot_so", str(exc)))
            err = True
        note = (
            str(vals[note_idx] or "").strip()
            if note_idx is not None and note_idx < len(vals)
            else ""
        )
        if not err and amt > 0:
            rows.append(ParsedOpeningDebtRow(row_num, apt, hk, amt, d, note or None))
    return rows, errors


def build_meter_template_bytes(
    *,
    include_samples: bool = True,
    sample_apartment_code: str = "A-1205",
    sample_period_hint: str = "2026-11",
) -> bytes:
    """Generate sample Excel template for UC12 utility meter import."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Du_lieu"
    headers = ["ma_can_ho", "ky_thang", "loai_dich_vu", "chi_so_cu", "chi_so_moi", "ghi_chu_goi"]
    fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    font = Font(color="FFFFFF", bold=True)
    for col_i, h in enumerate(headers, start=1):
        c = ws.cell(row=1, column=col_i, value=h)
        c.fill = fill
        c.font = font
        c.alignment = Alignment(horizontal="center")
        ws.column_dimensions[c.column_letter].width = 18
    if include_samples:
        apt = sample_apartment_code.strip() or "A-1205"
        period = sample_period_hint.strip() or "2026-11"
        ws.append([apt, period, "DIEN", 1200, 1340, ""])
        ws.append([apt, period, "NUOC", 450, 468, ""])
        ws.append([apt, period, "INTERNET", 0, 0, "FPT_GIGA"])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
