import re
from dataclasses import dataclass
from datetime import date, datetime

VALID_VEHICLE_TYPES = frozenset({"XE_MAY", "O_TO", "XE_DIEN"})
VALID_METER_SERVICES = frozenset({"DIEN", "NUOC", "INTERNET"})
VEHICLE_REQUIRED_HEADERS = ["ma_can_ho", "loai_xe", "bien_so", "ngay_bat_dau"]
METER_REQUIRED_HEADERS = ["ma_can_ho", "ky_thang", "loai_dich_vu", "chi_so_cu", "chi_so_moi"]
OPENING_DEBT_REQUIRED_HEADERS = ["ma_can_ho", "ma_ho_khau", "so_tien_ton_no_vnd", "ngay_chot_so"]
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


def validate_vehicle_rows(
    idx: dict[str, int], raw_rows: list[tuple[int, tuple[object, ...]]]
) -> tuple[list[ParsedVehicleRow], list[BillingImportError]]:
    """Validate extracted vehicle sheet rows using pure domain rules."""
    rows: list[ParsedVehicleRow] = []
    errors: list[BillingImportError] = []
    seen_plates: dict[str, int] = {}

    for row_num, vals in raw_rows:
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


def _parse_meter_counters(
    row_num: int, raw_cu: object, raw_moi: object, row_errors: list[BillingImportError]
) -> tuple[int, int]:
    try:
        cu = int(raw_cu)  # type: ignore[arg-type]
        moi = int(raw_moi)  # type: ignore[arg-type]
        if cu < 0 or moi < cu:
            raise ValueError
        return cu, moi
    except (TypeError, ValueError):
        row_errors.append(
            BillingImportError(row_num, "chi_so_moi", "Chỉ số cũ >= 0 và chỉ số mới >= chỉ số cũ.")
        )
        return 0, 0


def _validate_single_meter_row(
    row_num: int,
    vals: tuple[object, ...],
    idx: dict[str, int],
    note_idx: int | None,
) -> tuple[ParsedMeterRow | None, list[BillingImportError]]:
    row_errors: list[BillingImportError] = []
    apt = str(vals[idx["ma_can_ho"]] or "").strip().upper()
    ky = str(vals[idx["ky_thang"]] or "").strip()
    svc = str(vals[idx["loai_dich_vu"]] or "").strip().upper()
    if len(apt) < 2:
        row_errors.append(BillingImportError(row_num, "ma_can_ho", "Thiếu mã căn hộ."))
    if not _KY_THANG_RE.match(ky):
        row_errors.append(BillingImportError(row_num, "ky_thang", "Kỳ tháng phải có dạng YYYY-MM."))
    if svc not in VALID_METER_SERVICES:
        row_errors.append(
            BillingImportError(row_num, "loai_dich_vu", "Dịch vụ phải là DIEN, NUOC hoặc INTERNET.")
        )
    cu, moi = _parse_meter_counters(
        row_num, vals[idx["chi_so_cu"]], vals[idx["chi_so_moi"]], row_errors
    )
    if row_errors:
        return None, row_errors
    note = (
        str(vals[note_idx] or "").strip() if note_idx is not None and note_idx < len(vals) else ""
    )
    return ParsedMeterRow(row_num, apt, ky, svc, cu, moi, note or None), []


def validate_meter_rows(
    all_headers: list[str],
    idx: dict[str, int],
    raw_rows: list[tuple[int, tuple[object, ...]]],
) -> tuple[list[ParsedMeterRow], list[BillingImportError]]:
    """Validate extracted utility meter sheet rows using pure domain rules."""
    note_idx = all_headers.index("ghi_chu_goi") if "ghi_chu_goi" in all_headers else None
    rows: list[ParsedMeterRow] = []
    errors: list[BillingImportError] = []
    for row_num, vals in raw_rows:
        parsed_row, row_errors = _validate_single_meter_row(row_num, vals, idx, note_idx)
        if parsed_row is not None:
            rows.append(parsed_row)
        errors.extend(row_errors)
    return rows, errors


def validate_opening_debt_rows(
    all_headers: list[str],
    idx: dict[str, int],
    raw_rows: list[tuple[int, tuple[object, ...]]],
) -> tuple[list[ParsedOpeningDebtRow], list[BillingImportError]]:
    """Validate extracted opening-debt sheet rows using pure domain rules."""
    note_idx = all_headers.index("dien_giai") if "dien_giai" in all_headers else None
    rows: list[ParsedOpeningDebtRow] = []
    errors: list[BillingImportError] = []
    for row_num, vals in raw_rows:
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
