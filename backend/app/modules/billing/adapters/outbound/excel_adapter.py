from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.modules.billing.application.ports import BillingExcelParserPort
from app.modules.billing.domain.excel_imports import (
    METER_REQUIRED_HEADERS,
    OPENING_DEBT_REQUIRED_HEADERS,
    VEHICLE_REQUIRED_HEADERS,
    BillingImportError,
    ParsedMeterRow,
    ParsedOpeningDebtRow,
    ParsedVehicleRow,
    validate_meter_rows,
    validate_opening_debt_rows,
    validate_vehicle_rows,
)
from app.shared.adapters.files.excel_guard import open_safe_excel_sheet


def parse_vehicles_excel(
    file_bytes: bytes,
) -> tuple[list[ParsedVehicleRow], list[BillingImportError]]:
    """Open and parse UC11/UC20 vehicle Excel workbook."""
    _headers, idx, raw_rows = open_safe_excel_sheet(file_bytes, VEHICLE_REQUIRED_HEADERS)
    return validate_vehicle_rows(idx, raw_rows)


def parse_meter_readings_excel(
    file_bytes: bytes,
) -> tuple[list[ParsedMeterRow], list[BillingImportError]]:
    """Open and parse UC12 utility meter Excel workbook."""
    all_headers, idx, raw_rows = open_safe_excel_sheet(file_bytes, METER_REQUIRED_HEADERS)
    return validate_meter_rows(all_headers, idx, raw_rows)


def parse_opening_debt_excel(
    file_bytes: bytes,
) -> tuple[list[ParsedOpeningDebtRow], list[BillingImportError]]:
    """Open and parse UC20 opening debt Excel workbook."""
    all_headers, idx, raw_rows = open_safe_excel_sheet(file_bytes, OPENING_DEBT_REQUIRED_HEADERS)
    return validate_opening_debt_rows(all_headers, idx, raw_rows)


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


class OpenpyxlBillingParser(BillingExcelParserPort):
    def parse_vehicles(
        self, file_bytes: bytes
    ) -> tuple[list[ParsedVehicleRow], list[BillingImportError]]:
        return parse_vehicles_excel(file_bytes)

    def parse_meter_readings(
        self, file_bytes: bytes
    ) -> tuple[list[ParsedMeterRow], list[BillingImportError]]:
        return parse_meter_readings_excel(file_bytes)

    def parse_opening_debts(
        self, file_bytes: bytes
    ) -> tuple[list[ParsedOpeningDebtRow], list[BillingImportError]]:
        return parse_opening_debt_excel(file_bytes)

    def build_meter_template(
        self,
        *,
        include_samples: bool = True,
        sample_apartment_code: str = "A-1205",
        sample_period_hint: str = "2026-11",
    ) -> bytes:
        return build_meter_template_bytes(
            include_samples=include_samples,
            sample_apartment_code=sample_apartment_code,
            sample_period_hint=sample_period_hint,
        )
