from datetime import date
from io import BytesIO

import pytest
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config.settings import Settings
from app.modules.billing.adapters.outbound.excel_adapter import build_meter_template_bytes
from app.modules.reporting.domain.outbox_policy import render_reminder_email
from app.modules.residence.adapters.outbound.excel_adapter import build_migration_template_bytes
from app.seed import _resolve_initial_admin_password
from app.shared.adapters.persistence.system_settings import (
    SystemSettingORM,
    get_effective_settings,
    seed_default_system_settings,
    update_system_settings,
)
from app.shared.domain.exceptions import ValidationError


def test_system_settings_crud_and_validation() -> None:
    engine = create_engine("sqlite:///:memory:")
    SystemSettingORM.__table__.create(engine)  # type: ignore[attr-defined]
    Session = sessionmaker(bind=engine)
    cfg = Settings()

    with Session() as s:
        seed_default_system_settings(s, cfg)
        s.commit()

        eff = get_effective_settings(s, cfg)
        assert eff["building_name"] == "Chung cư BlueMoon"
        assert eff["include_template_samples"] == "true"

        updated = update_system_settings(
            s,
            cfg=cfg,
            updates={
                "building_name": "Chung cư Sunrise",
                "smtp_port": "2525",
                "include_template_samples": "false",
                "report_filename_prefix": "Sunrise_Tower",
            },
        )
        s.commit()

        assert updated["building_name"] == "Chung cư Sunrise"
        assert updated["smtp_port"] == "2525"
        assert updated["include_template_samples"] == "false"
        assert updated["report_filename_prefix"] == "Sunrise_Tower"

        with pytest.raises(ValidationError):
            update_system_settings(s, cfg=cfg, updates={"unknown_key": "abc"})
        with pytest.raises(ValidationError):
            update_system_settings(s, cfg=cfg, updates={"smtp_port": "not-a-number"})
        with pytest.raises(ValidationError):
            update_system_settings(s, cfg=cfg, updates={"include_template_samples": "maybe"})
        with pytest.raises(ValidationError):
            update_system_settings(s, cfg=cfg, updates={"grafana_url": "javascript:alert(1)"})
        with pytest.raises(ValidationError):
            update_system_settings(s, cfg=cfg, updates={"grafana_url": "//evil.example/grafana"})
        with pytest.raises(ValidationError):
            update_system_settings(s, cfg=cfg, updates={"smtp_from_email": "bad\r\nBcc: x@y.com"})

        valid_urls = update_system_settings(
            s,
            cfg=cfg,
            updates={"grafana_url": "https://monitor.bluemoon.local/grafana/"},
        )
        assert valid_urls["grafana_url"] == "https://monitor.bluemoon.local/grafana/"


def test_initial_admin_password_resolution_requires_secret_in_prod() -> None:
    prod_cfg = Settings(app_env="production", initial_admin_password=None)
    with pytest.raises(RuntimeError):
        _resolve_initial_admin_password(prod_cfg, None)

    custom_cfg = Settings(app_env="production", initial_admin_password="CustomProdPass!2026")
    assert _resolve_initial_admin_password(custom_cfg, None) == "CustomProdPass!2026"


def test_editable_email_and_excel_template_samples() -> None:
    subj, body = render_reminder_email(
        ten_dot="Đợt 12/2026",
        han_nop=date(2026, 12, 25),
        ma_can_ho="S-0808",
        ma_ho_khau="HK-S-0808",
        ten_chu_ho="Nguyễn An",
        tong_no_nhac=250_000,
        subject_prefix="[Sunrise]",
        management_board_name="BQL Tòa nhà Sunrise",
    )
    assert subj.startswith("[Sunrise] Thông báo nhắc nộp phí")
    assert "BQL Tòa nhà Sunrise" in body

    # Empty sample rows when include_samples=False
    empty_mig = build_migration_template_bytes("vehicle", include_samples=False)
    wb_empty = load_workbook(BytesIO(empty_mig))
    assert wb_empty["Du_lieu"].max_row == 1

    # Custom sample apartment code when include_samples=True
    custom_mig = build_migration_template_bytes(
        "vehicle", include_samples=True, sample_apartment_code="S-0808"
    )
    wb_custom = load_workbook(BytesIO(custom_mig))
    assert wb_custom["Du_lieu"]["A2"].value == "S-0808"

    empty_meter = build_meter_template_bytes(include_samples=False)
    assert load_workbook(BytesIO(empty_meter))["Du_lieu"].max_row == 1

    custom_meter = build_meter_template_bytes(
        include_samples=True, sample_apartment_code="S-0808", sample_period_hint="2027-01"
    )
    ws_meter = load_workbook(BytesIO(custom_meter))["Du_lieu"]
    assert ws_meter["A2"].value == "S-0808"
    assert ws_meter["B2"].value == "2027-01"
