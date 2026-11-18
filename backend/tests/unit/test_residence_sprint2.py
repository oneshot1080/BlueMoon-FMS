from datetime import date
from io import BytesIO

import pytest
from openpyxl import Workbook

from app.modules.residence.adapters.outbound.excel_adapter import (
    build_migration_template_bytes,
    parse_residence_excel,
)
from app.modules.residence.domain.excel_migration import RESIDENCE_IMPORT_HEADERS
from app.modules.residence.domain.rules import (
    classify_age_group,
    compute_resident_demographics,
    ensure_resident_status_transition_allowed,
    is_expiring_soon,
    validate_cccd_format,
    validate_resident_payload,
    validate_temp_extension,
    validate_temp_residence_dates,
)
from app.shared.domain.exceptions import ValidationError


def test_resident_validation_and_br05_rules() -> None:
    assert validate_cccd_format("  001088012345 ") == "001088012345"
    assert validate_cccd_format("   ") is None
    with pytest.raises(ValidationError):
        validate_cccd_format("12345")

    validate_resident_payload(
        ho_ten="Nguyễn Văn An",
        ngay_sinh=date(1990, 5, 1),
        gioi_tinh="NAM",
        trang_thai="THUONG_TRU",
        as_of=date(2026, 11, 17),
    )
    with pytest.raises(ValidationError):
        validate_resident_payload(
            ho_ten="Bé Tí",
            ngay_sinh=date(2027, 1, 1),
            gioi_tinh="NAM",
            trang_thai="THUONG_TRU",
            as_of=date(2026, 11, 17),
        )

    with pytest.raises(ValidationError):
        ensure_resident_status_transition_allowed(
            is_current_head=True, target_status="DA_CHUYEN_DI"
        )
    ensure_resident_status_transition_allowed(is_current_head=False, target_status="DA_MAT")


def test_temp_residence_rules_and_demographics() -> None:
    validate_temp_residence_dates(date(2026, 11, 1), date(2026, 11, 10))
    with pytest.raises(ValidationError):
        validate_temp_residence_dates(date(2026, 11, 10), date(2026, 11, 1))

    validate_temp_extension("HIEU_LUC", date(2026, 11, 1), date(2026, 12, 1))
    with pytest.raises(ValidationError):
        validate_temp_extension("HET_HAN", date(2026, 11, 1), date(2026, 12, 1))

    assert is_expiring_soon(date(2026, 11, 20), as_of=date(2026, 11, 17), within_days=7)
    assert not is_expiring_soon(date(2026, 12, 10), as_of=date(2026, 11, 17), within_days=7)

    as_of = date(2026, 11, 17)
    assert classify_age_group(date(2023, 1, 1), as_of=as_of) == "0-5"
    assert classify_age_group(date(2014, 1, 1), as_of=as_of) == "6-17"
    assert classify_age_group(date(1990, 1, 1), as_of=as_of) == "18-59"
    assert classify_age_group(date(1955, 1, 1), as_of=as_of) == "60+"

    stats = compute_resident_demographics(
        [
            (date(2023, 1, 1), "NAM", "THUONG_TRU"),
            (date(1990, 1, 1), "NU", "TAM_TRU"),
            (date(1955, 1, 1), "NAM", "DA_CHUYEN_DI"),
        ],
        as_of=as_of,
    )
    assert stats["active_total"] == 2
    assert stats["by_gender"] == {"KHAC": 0, "NAM": 1, "NU": 1}
    assert stats["by_age_group"] == {"0-5": 1, "6-17": 0, "18-59": 1, "60+": 0}
    assert stats["by_status"]["DA_CHUYEN_DI"] == 1


def test_excel_migration_templates_and_parser() -> None:
    for kind in ("residence", "vehicle", "opening_debt"):
        raw = build_migration_template_bytes(kind)
        assert len(raw) > 1000

    res_bytes = build_migration_template_bytes("residence")
    rows, errors = parse_residence_excel(res_bytes)
    assert errors == []
    assert len(rows) == 3
    assert rows[0].ma_can_ho == "B-0501"
    assert rows[0].so_cccd == "001085001122"
    assert rows[2].so_cccd is None

    # Build invalid workbook with duplicate CCCD & bad date
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(RESIDENCE_IMPORT_HEADERS)
    ws.append(
        [
            "A-0101",
            1,
            70,
            "15/01/2026",
            "An",
            "01/01/1990",
            "NAM",
            "001090000001",
            "Chủ hộ",
            "",
            "THUONG_TRU",
        ]
    )
    ws.append(
        [
            "A-0101",
            1,
            70,
            "bad-date",
            "Bình",
            "01/01/1992",
            "NU",
            "001090000001",
            "Vợ",
            "",
            "THUONG_TRU",
        ]
    )
    buf = BytesIO()
    wb.save(buf)
    valid_rows, row_errs = parse_residence_excel(buf.getvalue())
    assert len(valid_rows) == 1
    assert len(row_errs) == 2
