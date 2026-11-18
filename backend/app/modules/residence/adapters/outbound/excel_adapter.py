from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from app.modules.residence.application.ports import ResidenceExcelParserPort
from app.modules.residence.domain.excel_migration import (
    OPENING_DEBT_TEMPLATE_HEADERS,
    RESIDENCE_IMPORT_HEADERS,
    VEHICLE_TEMPLATE_HEADERS,
    ImportRowError,
    ParsedResidenceRow,
    validate_residence_rows,
)
from app.shared.adapters.files.excel_guard import open_safe_excel_sheet
from app.shared.domain.exceptions import ValidationError


def parse_residence_excel(
    file_bytes: bytes,
) -> tuple[list[ParsedResidenceRow], list[ImportRowError]]:
    """Open and validate UC05/UC20 Căn hộ – Hộ khẩu – Nhân khẩu Excel workbook."""
    _headers, col_idx, raw_rows = open_safe_excel_sheet(file_bytes, RESIDENCE_IMPORT_HEADERS)
    return validate_residence_rows(col_idx, raw_rows)


def _style_sheet(ws, headers: list[str], widths: dict[str, int]) -> None:  # type: ignore[no-untyped-def]
    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    for idx, col_name in enumerate(headers, start=1):
        c = ws.cell(row=1, column=idx, value=col_name)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[c.column_letter].width = widths.get(col_name, 18)
    ws.freeze_panes = "A2"


def _add_instructions_sheet(wb: Workbook, lines: list[tuple[str, str]]) -> None:
    guide = wb.create_sheet("Huong_dan")
    guide.column_dimensions["A"].width = 28
    guide.column_dimensions["B"].width = 72
    guide.append(["Trường dữ liệu", "Quy định nhập liệu chuẩn BlueMoon-FMS"])
    guide["A1"].font = Font(bold=True)
    guide["B1"].font = Font(bold=True)
    for field_name, desc in lines:
        guide.append([field_name, desc])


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

        for dv in (dv_gender, dv_status, dv_cccd, dv_tang, dv_area):
            ws.add_data_validation(dv)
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


class OpenpyxlResidenceParser(ResidenceExcelParserPort):
    def parse_residence(
        self, file_bytes: bytes
    ) -> tuple[list[ParsedResidenceRow], list[ImportRowError]]:
        return parse_residence_excel(file_bytes)
