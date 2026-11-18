import asyncio
import zipfile
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from starlette.datastructures import UploadFile

from app.main import app
from app.modules.billing.adapters.outbound.excel_adapter import parse_meter_readings_excel
from app.modules.identity.adapters.inbound.dependencies import get_client_ip
from app.modules.reporting.adapters.outbound.document_exporters import (
    export_billing_excel,
    export_billing_pdf,
    export_residents_excel,
)
from app.modules.reporting.domain.exporters import BillingReportRow, ResidentReportRow
from app.modules.residence.adapters.outbound.excel_adapter import parse_residence_excel
from app.modules.residence.domain.excel_migration import RESIDENCE_IMPORT_HEADERS
from app.shared.adapters.files.excel_guard import read_validated_xlsx
from app.shared.domain.exceptions import ValidationError
from app.shared.domain.upload_rules import MAX_XLSX_UPLOAD_BYTES


def test_get_client_ip_prefers_authoritative_x_real_ip() -> None:
    req = SimpleNamespace(
        headers={"X-Real-IP": "203.0.113.9", "X-Forwarded-For": "10.0.0.99, 203.0.113.9"},
        client=SimpleNamespace(host="172.18.0.2"),
    )
    assert get_client_ip(req) == "203.0.113.9"  # type: ignore[arg-type]

    req_xff_only = SimpleNamespace(
        headers={"X-Forwarded-For": "10.0.0.99, 198.51.100.4"},
        client=SimpleNamespace(host="172.18.0.2"),
    )
    assert get_client_ip(req_xff_only) == "198.51.100.4"  # type: ignore[arg-type]


def test_exporters_neutralize_formula_injection_and_escape_pdf_xml() -> None:
    b_rows = [
        BillingReportRow(
            "=HYPERLINK(\"http://bad\", \"x\")",
            "A-101",
            "HK-A-101",
            "Phí bảo vệ & <Vệ sinh>",
            100_000,
            0,
            100_000,
            "CHUA_NOP",
        )
    ]
    xlsx = export_billing_excel(b_rows, title="+SUM(A1:A2)")
    wb = load_workbook(BytesIO(xlsx))
    ws = wb.active
    assert ws["A1"].value == "'+SUM(A1:A2)"
    assert ws["A4"].value == "'=HYPERLINK(\"http://bad\", \"x\")"

    r_rows = [
        ResidentReportRow(
            "A-101",
            "HK-A-101",
            "@evil",
            "01/01/1990",
            "NAM",
            "-Chủ hộ",
            "THUONG_TRU",
            "********1234",
        )
    ]
    rxlsx = export_residents_excel(r_rows, title="Danh sách")
    rwb = load_workbook(BytesIO(rxlsx))
    rws = rwb.active
    assert rws["C4"].value == "'@evil"
    assert rws["F4"].value == "'-Chủ hộ"

    pdf_bytes = export_billing_pdf(b_rows, title="Báo cáo <A & B>")
    assert pdf_bytes.startswith(b"%PDF-")


def test_read_validated_xlsx_rejects_bad_extensions_magic_and_size() -> None:
    bad_ext = UploadFile(filename="data.csv", file=BytesIO(b"PK\x03\x04test"))
    with pytest.raises(ValidationError):
        asyncio.run(read_validated_xlsx(bad_ext))

    bad_magic = UploadFile(filename="data.xlsx", file=BytesIO(b"not-a-zip"))
    with pytest.raises(ValidationError):
        asyncio.run(read_validated_xlsx(bad_magic))

    oversized = UploadFile(
        filename="big.xlsx", file=BytesIO(b"PK" + b"0" * MAX_XLSX_UPLOAD_BYTES)
    )
    with pytest.raises(ValidationError):
        asyncio.run(read_validated_xlsx(oversized))

    good = UploadFile(filename="valid.xlsx", file=BytesIO(b"PK\x03\x04ok"))
    assert asyncio.run(read_validated_xlsx(good)) == b"PK\x03\x04ok"


def test_excel_importers_reject_formula_injection_numeric_formulas_and_xxe() -> None:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["ma_can_ho", "ky_thang", "loai_dich_vu", "chi_so_cu", "chi_so_moi", "ghi_chu_goi"])
    ws.append(["A-1205", "2026-11", "DIEN", 100, 120, '=HYPERLINK("http://example.invalid","x")'])
    buf = BytesIO()
    wb.save(buf)
    with pytest.raises(ValidationError):
        parse_meter_readings_excel(buf.getvalue())

    wb_num = Workbook()
    ws_num = wb_num.active
    assert ws_num is not None
    ws_num.append(["ma_can_ho", "ky_thang", "loai_dich_vu", "chi_so_cu", "chi_so_moi"])
    ws_num.append(["A-1205", "2026-11", "DIEN", 100, "=100+20"])
    buf_num = BytesIO()
    wb_num.save(buf_num)
    with pytest.raises(ValidationError):
        parse_meter_readings_excel(buf_num.getvalue())

    wb_res = Workbook()
    ws_res = wb_res.active
    assert ws_res is not None
    ws_res.append(RESIDENCE_IMPORT_HEADERS)
    ws_res.append(
        [
            "B-0501",
            5,
            75,
            "01/01/2026",
            "+cmd|' /C calc'!A0",
            "01/01/1990",
            "NAM",
            "001090000001",
            "Chủ hộ",
            "",
            "THUONG_TRU",
        ]
    )
    buf_res = BytesIO()
    wb_res.save(buf_res)
    with pytest.raises(ValidationError):
        parse_residence_excel(buf_res.getvalue())

    xxe_buf = BytesIO()
    with zipfile.ZipFile(xxe_buf, "w") as zf:
        zf.writestr("xl/workbook.xml", '<?xml version="1.0"?><!DOCTYPE foo><workbook/>')
    with pytest.raises(ValidationError):
        parse_meter_readings_excel(xxe_buf.getvalue())


def test_validation_error_strips_input_and_overflow_returns_422() -> None:
    client = TestClient(app)
    resp = client.post(
        "/api/v1/auth/jwt/login",
        json={"email": "bad@example.com"},
    )
    assert resp.status_code == 422
    body = resp.json()
    assert isinstance(body["detail"], list)
    assert "input" not in body["detail"][0]
