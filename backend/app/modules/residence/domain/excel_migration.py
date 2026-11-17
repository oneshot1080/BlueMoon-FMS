from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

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


def parse_residence_excel(
    file_bytes: bytes,
) -> tuple[list[ParsedResidenceRow], list[ImportRowError]]:
    """Parse and validate UC05/UC20 Căn hộ – Hộ khẩu – Nhân khẩu Excel sheet."""
    try:
        wb = load_workbook(filename=BytesIO(file_bytes), data_only=True)
    except Exception as exc:
        raise ValidationError(f"Không thể đọc tệp Excel (.xlsx): {exc}") from exc

    ws = wb["Du_lieu"] if "Du_lieu" in wb.sheetnames else wb.active
    if ws is None:
        raise ValidationError("Tệp Excel không có sheet dữ liệu hợp lệ.")

    header_cells = [
        str(c or "").strip() for c in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    ]
    missing_cols = [h for h in RESIDENCE_IMPORT_HEADERS if h not in header_cells]
    if missing_cols:
        raise ValidationError(f"Thiếu cột bắt buộc trong Excel: {', '.join(missing_cols)}.")

    col_idx = {name: header_cells.index(name) for name in RESIDENCE_IMPORT_HEADERS}
    parsed: list[ParsedResidenceRow] = []
    errors: list[ImportRowError] = []
    seen_cccd_rows: dict[str, int] = {}

    for row_num, values in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not values or all(v is None or str(v).strip() == "" for v in values):
            continue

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


def _style_sheet(ws, headers: list[str], widths: dict[str, int]) -> None:  # type: ignore[no-untyped-def]
    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    for idx, col_name in enumerate(headers, start=1):
        c = ws.cell(row=1, column=idx, value=col_name)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center")
        col_letter = c.column_letter
        ws.column_dimensions[col_letter].width = widths.get(col_name, 18)
    ws.freeze_panes = "A2"


def _add_instructions_sheet(wb: Workbook, lines: list[tuple[str, str]]) -> None:
    guide = wb.create_sheet("Huong_dan")
    guide.column_dimensions["A"].width = 28
    guide.column_dimensions["B"].width = 88
    guide["A1"] = "Hạng mục / Cột"
    guide["B1"] = "Quy tắc nhập liệu chuẩn Data Migration (UC20)"
    for cell_ref in ("A1", "B1"):
        guide[cell_ref].font = Font(bold=True, color="FFFFFF")
        guide[cell_ref].fill = PatternFill(
            start_color="1F4E79", end_color="1F4E79", fill_type="solid"
        )
    for idx, (col, desc) in enumerate(lines, start=2):
        guide.cell(row=idx, column=1, value=col).font = Font(bold=True)
        guide.cell(row=idx, column=2, value=desc)


def build_migration_template_bytes(
    kind: str,
    *,
    include_samples: bool = True,
    sample_apartment_code: str | None = None,
) -> bytes:
    """Generate one of the 3 standardized Excel workbooks with validation rules."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Du_lieu"
    res_apt_sample = (sample_apartment_code or "").strip() or "B-0501"
    apt_sample = (sample_apartment_code or "").strip() or "A-1205"

    if kind == "residence":
        _style_sheet(
            ws,
            RESIDENCE_IMPORT_HEADERS,
            {
                "ma_can_ho": 14,
                "tang": 8,
                "dien_tich_m2": 14,
                "ngay_lap": 14,
                "ho_ten": 26,
                "ngay_sinh": 14,
                "gioi_tinh": 12,
                "so_cccd": 16,
                "quan_he_chu_ho": 16,
                "email_lien_he": 28,
                "trang_thai": 16,
            },
        )
        sample_rows = [
            [
                res_apt_sample,
                5,
                76.5,
                "15/01/2026",
                "Phạm Minh Tuấn",
                "10/04/1985",
                "NAM",
                "001085001122",
                "Chủ hộ",
                "tuan.pham@example.local",
                "THUONG_TRU",
            ],
            [
                res_apt_sample,
                5,
                76.5,
                "15/01/2026",
                "Lê Thu Hương",
                "22/09/1989",
                "NU",
                "001189003344",
                "Vợ",
                "",
                "THUONG_TRU",
            ],
            [
                res_apt_sample,
                5,
                76.5,
                "15/01/2026",
                "Phạm Gia Bảo",
                "05/03/2018",
                "NAM",
                "",
                "Con",
                "",
                "THUONG_TRU",
            ],
        ]
        if include_samples:
            for r_idx, row_vals in enumerate(sample_rows, start=2):
                for c_idx, val in enumerate(row_vals, start=1):
                    cell = ws.cell(row=r_idx, column=c_idx, value=val)
                    if RESIDENCE_IMPORT_HEADERS[c_idx - 1] == "so_cccd":
                        cell.number_format = "@"

        for r_idx in range(2, 502):
            ws.cell(row=r_idx, column=8).number_format = "@"

        dv_gender = DataValidation(type="list", formula1='"NAM,NU,KHAC"', allow_blank=False)
        dv_status = DataValidation(
            type="list", formula1='"THUONG_TRU,TAM_TRU,TAM_VANG"', allow_blank=False
        )
        dv_cccd = DataValidation(
            type="textLength", operator="equal", formula1="12", allow_blank=True
        )
        dv_cccd.error = "Số CCCD phải gồm đúng 12 chữ số (định dạng Text giữ số 0 đầu)."
        dv_tang = DataValidation(
            type="whole", operator="greaterThan", formula1="0", allow_blank=False
        )
        dv_area = DataValidation(
            type="decimal", operator="greaterThan", formula1="0", allow_blank=False
        )

        ws.add_data_validation(dv_gender)
        ws.add_data_validation(dv_status)
        ws.add_data_validation(dv_cccd)
        ws.add_data_validation(dv_tang)
        ws.add_data_validation(dv_area)

        dv_tang.add("B2:B501")
        dv_area.add("C2:C501")
        dv_gender.add("G2:G501")
        dv_cccd.add("H2:H501")
        dv_status.add("K2:K501")

        _add_instructions_sheet(
            wb,
            [
                (
                    "ma_can_ho",
                    "Mã căn hộ duy nhất (VD: A-1205). Mỗi căn hộ chỉ lập 1 hộ khẩu hiệu lực.",
                ),
                ("ngay_lap / ngay_sinh", "Nhập theo định dạng dd/MM/yyyy hoặc yyyy-MM-dd."),
                ("so_cccd", "Định dạng Text (@), đủ 12 chữ số; trẻ em chưa có CCCD để trống."),
                (
                    "quan_he_chu_ho",
                    "Dòng có giá trị 'Chủ hộ' sẽ được gán làm chu_ho_id của hộ khẩu.",
                ),
                (
                    "dry_run",
                    "Luôn tải lên với chế độ Kiểm tra thử (Dry-run) trước khi ghi chính thức.",
                ),
            ],
        )

    elif kind == "vehicle":
        _style_sheet(
            ws,
            VEHICLE_TEMPLATE_HEADERS,
            {"ma_can_ho": 16, "loai_xe": 14, "bien_so": 18, "ngay_bat_dau": 16, "ghi_chu": 32},
        )
        if include_samples:
            ws.append([apt_sample, "XE_MAY", "29E2-123.45", "01/02/2026", "Xe chính chủ"])
            ws.append([apt_sample, "O_TO", "30H-888.99", "01/02/2026", "Hầm B1"])
        dv_type = DataValidation(type="list", formula1='"XE_MAY,O_TO,XE_DIEN"', allow_blank=False)
        ws.add_data_validation(dv_type)
        dv_type.add("B2:B501")
        _add_instructions_sheet(
            wb,
            [
                ("loai_xe", "Chọn một trong các giá trị: XE_MAY, O_TO, XE_DIEN."),
                (
                    "bien_so",
                    "Biển số xe đang gửi (duy nhất trên toàn chung cư khi ở trạng thái DANG_GUI).",
                ),
                ("ngay_bat_dau", "Định dạng dd/MM/yyyy."),
            ],
        )

    elif kind == "opening_debt":
        _style_sheet(
            ws,
            OPENING_DEBT_TEMPLATE_HEADERS,
            {
                "ma_can_ho": 14,
                "ma_ho_khau": 18,
                "ten_chu_ho": 24,
                "so_tien_ton_no_vnd": 22,
                "ngay_chot_so": 16,
                "dien_giai": 36,
            },
        )
        if include_samples:
            ws.append(
                [
                    apt_sample,
                    f"HK-{apt_sample}",
                    "Trần Quốc Bảo",
                    450000,
                    "31/12/2025",
                    "Công nợ tồn đầu kỳ",
                ]
            )
        dv_amt = DataValidation(
            type="decimal", operator="greaterThanOrEqual", formula1="0", allow_blank=False
        )
        ws.add_data_validation(dv_amt)
        dv_amt.add("D2:D501")
        _add_instructions_sheet(
            wb,
            [
                (
                    "so_tien_ton_no_vnd",
                    "Số tiền VNĐ >= 0 chốt tại thời điểm bàn giao trước Go-live (UC20).",
                ),
                (
                    "ngay_chot_so",
                    "Định dạng dd/MM/yyyy. Kế toán & BQT ký biên bản đối soát trước khi nạp.",
                ),
            ],
        )
    else:
        raise ValidationError(f"Loại mẫu Excel '{kind}' không được hỗ trợ.")

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
