from datetime import date
from io import BytesIO

import pytest
from openpyxl import Workbook

from app.modules.billing.adapters.outbound.excel_adapter import (
    build_meter_template_bytes,
    parse_meter_readings_excel,
    parse_opening_debt_excel,
    parse_vehicles_excel,
)
from app.modules.reporting.adapters.outbound.document_exporters import (
    export_billing_excel,
    export_billing_pdf,
    export_residents_excel,
)
from app.modules.reporting.domain.exporters import (
    BillingReportRow,
    ResidentReportRow,
)
from app.modules.reporting.domain.outbox_policy import (
    DebtorTarget,
    build_reminder_outbox_plan,
    render_reminder_email,
)
from app.shared.domain.exceptions import ConflictError


def test_outbox_reminder_policy_and_email_template() -> None:
    with pytest.raises(ConflictError):
        build_reminder_outbox_plan(
            dot_trang_thai="DA_KHOA",
            debtors=[],
            sent_today_count=0,
            daily_quota=300,
        )

    debtors = [
        DebtorTarget(1, "HK-A-101", "A-101", "An", "an@example.local", 500_000),
        DebtorTarget(2, "HK-A-102", "A-102", "Bình", None, 200_000),
        DebtorTarget(3, "HK-A-103", "A-103", "Châu", "chau@example.local", 0),
        DebtorTarget(4, "HK-A-104", "A-104", "Dũng", "dung@example.local", 300_000),
    ]
    planned, rem_quota = build_reminder_outbox_plan(
        dot_trang_thai="DANG_THU",
        debtors=debtors,
        sent_today_count=299,
        daily_quota=300,
    )
    assert rem_quota == 0
    assert [(p.ho_khau_id, p.trang_thai) for p in planned] == [
        (1, "DANG_CHO"),
        (2, "KHONG_CO_EMAIL"),
    ]

    subj, body = render_reminder_email(
        ten_dot="Đợt 11/2026",
        han_nop=date(2026, 11, 25),
        ma_can_ho="A-101",
        ma_ho_khau="HK-A-101",
        ten_chu_ho="An",
        tong_no_nhac=500_000,
    )
    assert "A-101" in subj
    assert "500,000 VNĐ" in body


def test_excel_and_pdf_exporters() -> None:
    b_rows = [
        BillingReportRow(
            "Đợt 11/2026",
            "A-1205",
            "HK-A-1205",
            "Phí quản lý",
            560_000,
            200_000,
            360_000,
            "NOP_MOT_PHAN",
        )
    ]
    xlsx = export_billing_excel(b_rows, title="Báo cáo Thu phí")
    assert len(xlsx) > 1000
    pdf = export_billing_pdf(b_rows, title="Báo cáo Thu phí")
    assert pdf.startswith(b"%PDF-")

    r_rows = [
        ResidentReportRow(
            "A-1205",
            "HK-A-1205",
            "Trần Quốc Bảo",
            "12/05/1988",
            "NAM",
            "Chủ hộ",
            "THUONG_TRU",
            "********2345",
        )
    ]
    r_xlsx = export_residents_excel(r_rows, title="Danh sách Dân cư")
    assert len(r_xlsx) > 1000


def test_vehicle_meter_and_opening_debt_excel_parsers() -> None:
    meter_tpl = build_meter_template_bytes()
    m_rows, m_errs = parse_meter_readings_excel(meter_tpl)
    assert m_errs == []
    assert len(m_rows) == 3

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["ma_can_ho", "loai_xe", "bien_so", "ngay_bat_dau"])
    ws.append(["A-1205", "XE_MAY", "29E2-111.22", "01/11/2026"])
    ws.append(["A-1206", "XE_MAY", "29E2-111.22", "01/11/2026"])
    buf = BytesIO()
    wb.save(buf)
    v_rows, v_errs = parse_vehicles_excel(buf.getvalue())
    assert len(v_rows) == 1
    assert len(v_errs) == 1

    wb2 = Workbook()
    ws2 = wb2.active
    assert ws2 is not None
    ws2.append(["ma_can_ho", "ma_ho_khau", "so_tien_ton_no_vnd", "ngay_chot_so", "dien_giai"])
    ws2.append(["A-1205", "HK-A-1205", 450000, "31/12/2025", "Tồn cũ"])
    ws2.append(["A-1206", "HK-A-1206", -100, "bad", "Lỗi"])
    buf2 = BytesIO()
    wb2.save(buf2)
    od_rows, od_errs = parse_opening_debt_excel(buf2.getvalue())
    assert len(od_rows) == 1
    assert len(od_errs) == 2
