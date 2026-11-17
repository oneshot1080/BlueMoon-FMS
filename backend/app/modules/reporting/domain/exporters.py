from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape as _xml_escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_excel_text(value: str | None) -> str:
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


_UNICODE_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
    "/usr/share/fonts/liberation-sans-fonts/LiberationSans-Regular.ttf",
    "/usr/share/fonts/google-noto-vf/NotoSans[wght].ttf",
)


def _resolve_pdf_font() -> str:
    if "BlueMoonSans" in pdfmetrics.getRegisteredFontNames():
        return "BlueMoonSans"
    for candidate in _UNICODE_FONT_CANDIDATES:
        if Path(candidate).exists():
            pdfmetrics.registerFont(TTFont("BlueMoonSans", candidate))
            return "BlueMoonSans"
    return "Helvetica"


def export_billing_excel(rows: list[BillingReportRow], *, title: str) -> bytes:
    """Export billing & debt collection report to formatted Excel (.xlsx) via openpyxl."""
    wb = Workbook()
    ws = wb.active
    if ws is None:
        raise ValueError("Không thể khởi tạo worksheet Excel.")
    ws.title = "Bao_cao_Thu_phi"

    ws.append([_safe_excel_text(title)])
    ws["A1"].font = Font(bold=True, size=13, color="1F4E79")
    ws.append([])

    headers = [
        "Đợt thu",
        "Căn hộ",
        "Mã hộ khẩu",
        "Khoản thu",
        "Phải nộp (VNĐ)",
        "Đã nộp (VNĐ)",
        "Còn lại (VNĐ)",
        "Trạng thái",
    ]
    ws.append(headers)
    fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    hfont = Font(bold=True, color="FFFFFF")
    for idx, _h in enumerate(headers, start=1):
        c = ws.cell(row=3, column=idx)
        c.fill = fill
        c.font = hfont
        c.alignment = Alignment(horizontal="center")

    widths = [24, 12, 16, 26, 18, 18, 18, 16]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(row=3, column=i).column_letter].width = w

    total_due = 0
    total_paid = 0
    total_rem = 0
    for r in rows:
        total_due += r.so_tien_phai_nop
        total_paid += r.so_tien_da_nop
        total_rem += r.con_lai
        ws.append(
            [
                _safe_excel_text(r.ten_dot),
                _safe_excel_text(r.ma_can_ho),
                _safe_excel_text(r.ma_ho_khau),
                _safe_excel_text(r.ten_khoan_thu),
                r.so_tien_phai_nop,
                r.so_tien_da_nop,
                r.con_lai,
                _safe_excel_text(r.trang_thai),
            ]
        )
        row_idx = ws.max_row
        for col_i in (5, 6, 7):
            ws.cell(row=row_idx, column=col_i).number_format = "#,##0"

    ws.append(["TỔNG CỘNG", "", "", "", total_due, total_paid, total_rem, ""])
    sum_row = ws.max_row
    for col_i in range(1, 9):
        cell = ws.cell(row=sum_row, column=col_i)
        cell.font = Font(bold=True)
        if col_i in (5, 6, 7):
            cell.number_format = "#,##0"

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_billing_pdf(rows: list[BillingReportRow], *, title: str) -> bytes:
    """Export billing & debt collection report to PDF using pure-Python ReportLab."""
    font_name = _resolve_pdf_font()
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=28, rightMargin=28, topMargin=32, bottomMargin=32
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "BMTitle",
        parent=styles["Heading2"],
        fontName=font_name,
        fontSize=13,
        textColor=colors.HexColor("#1f4e79"),
    )
    cell_style = ParagraphStyle("BMCell", parent=styles["Normal"], fontName=font_name, fontSize=8.5)

    elements = [Paragraph(_xml_escape(title), title_style), Spacer(1, 12)]

    table_data = [
        [
            Paragraph("Đợt thu", cell_style),
            Paragraph("Căn hộ", cell_style),
            Paragraph("Khoản thu", cell_style),
            Paragraph("Phải nộp", cell_style),
            Paragraph("Đã nộp", cell_style),
            Paragraph("Còn lại", cell_style),
            Paragraph("Trạng thái", cell_style),
        ]
    ]
    total_due = 0
    total_paid = 0
    total_rem = 0
    for r in rows:
        total_due += r.so_tien_phai_nop
        total_paid += r.so_tien_da_nop
        total_rem += r.con_lai
        table_data.append(
            [
                Paragraph(_xml_escape(r.ten_dot), cell_style),
                Paragraph(_xml_escape(r.ma_can_ho), cell_style),
                Paragraph(_xml_escape(r.ten_khoan_thu), cell_style),
                Paragraph(f"{r.so_tien_phai_nop:,}", cell_style),
                Paragraph(f"{r.so_tien_da_nop:,}", cell_style),
                Paragraph(f"{r.con_lai:,}", cell_style),
                Paragraph(_xml_escape(r.trang_thai), cell_style),
            ]
        )
    table_data.append(
        [
            Paragraph("TỔNG CỘNG", cell_style),
            Paragraph("", cell_style),
            Paragraph("", cell_style),
            Paragraph(f"{total_due:,}", cell_style),
            Paragraph(f"{total_paid:,}", cell_style),
            Paragraph(f"{total_rem:,}", cell_style),
            Paragraph("", cell_style),
        ]
    )

    tbl = Table(table_data, colWidths=[110, 52, 118, 66, 66, 66, 60])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#f1f5f9")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(tbl)
    doc.build(elements)
    return buf.getvalue()


def export_residents_excel(rows: list[ResidentReportRow], *, title: str) -> bytes:
    """Export resident census summary (masked CCCD for safety) to Excel (.xlsx)."""
    wb = Workbook()
    ws = wb.active
    if ws is None:
        raise ValueError("Không thể khởi tạo worksheet Excel.")
    ws.title = "Bao_cao_Dan_cu"
    ws.append([_safe_excel_text(title)])
    ws["A1"].font = Font(bold=True, size=13, color="1F4E79")
    ws.append([])
    headers = [
        "Căn hộ",
        "Mã hộ",
        "Họ tên",
        "Ngày sinh",
        "Giới tính",
        "Quan hệ",
        "Trạng thái",
        "CCCD (che)",
    ]
    ws.append(headers)
    fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    for idx, _h in enumerate(headers, start=1):
        c = ws.cell(row=3, column=idx)
        c.fill = fill
        c.font = Font(bold=True, color="FFFFFF")
    for i, w in enumerate([12, 16, 26, 14, 12, 16, 16, 16], start=1):
        ws.column_dimensions[ws.cell(row=3, column=i).column_letter].width = w
    for r in rows:
        ws.append(
            [
                _safe_excel_text(r.ma_can_ho),
                _safe_excel_text(r.ma_ho_khau),
                _safe_excel_text(r.ho_ten),
                _safe_excel_text(r.ngay_sinh),
                _safe_excel_text(r.gioi_tinh),
                _safe_excel_text(r.quan_he_chu_ho),
                _safe_excel_text(r.trang_thai),
                _safe_excel_text(r.so_cccd_masked),
            ]
        )
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
