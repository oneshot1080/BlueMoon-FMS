import os
from datetime import date
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient

from alembic import command
from app.bootstrap import build_container
from app.config.settings import Settings
from app.main import app
from app.modules.reporting.application.ports import EmailSenderPort
from app.seed import seed_session

TEST_PG_URL = os.getenv("BLUEMOON_INTEGRATION_DB_URL")

pytestmark = pytest.mark.skipif(
    not TEST_PG_URL,
    reason="Set BLUEMOON_INTEGRATION_DB_URL to run PostgreSQL 16 integration tests.",
)


class _RecordingEmailSender(EmailSenderPort):
    def __init__(self, *, should_fail: bool = False) -> None:
        self.sent: list[tuple[str, str, str]] = []
        self.should_fail = should_fail

    async def send_email(self, *, to_email: str, subject: str, body: str) -> None:
        if self.should_fail:
            raise RuntimeError("SMTP relay unavailable")
        self.sent.append((to_email, subject, body))


@pytest.fixture()
def client():
    assert TEST_PG_URL is not None
    alembic_cfg = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    alembic_cfg.set_main_option(
        "script_location", str(Path(__file__).resolve().parents[2] / "alembic")
    )
    alembic_cfg.set_main_option("sqlalchemy.url", TEST_PG_URL)
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")

    secrets_dir = str(Path(__file__).resolve().parents[3] / "secrets")
    cfg = Settings(secrets_dir=secrets_dir)
    container = build_container(settings=cfg, database_url=TEST_PG_URL)

    with container.session_factory() as s:
        seed_session(s)

    app.state.container = container
    app.state.email_sender_override = None
    with TestClient(app) as tc:
        yield tc, container
    app.state.email_sender_override = None


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_sprint4_vehicles_meters_outbox_stats_and_exports_e2e(client) -> None:
    tc, _container = client

    admin_tok = tc.post(
        "/api/v1/auth/jwt/login",
        json={"email": "admin@bluemoon-fms.local", "password": "BlueMoon@Admin2026!"},
    ).json()["access_token"]

    for email, name, role in [
        ("tt4@bluemoon-fms.local", "Tổ trưởng 4", "TO_TRUONG"),
        ("kt4@bluemoon-fms.local", "Kế toán 4", "KE_TOAN"),
    ]:
        tc.post(
            "/api/v1/admin/users",
            headers=_h(admin_tok),
            json={"email": email, "password": "UserPass123", "ho_ten": name, "vai_tro": role},
        )

    tt_tok = tc.post(
        "/api/v1/auth/jwt/login",
        json={"email": "tt4@bluemoon-fms.local", "password": "UserPass123"},
    ).json()["access_token"]
    kt_tok = tc.post(
        "/api/v1/auth/jwt/login",
        json={"email": "kt4@bluemoon-fms.local", "password": "UserPass123"},
    ).json()["access_token"]

    # Create A-1205 (with email) & A-1206 (no email)
    a1 = tc.post(
        "/api/v1/can-ho",
        headers=_h(tt_tok),
        json={"ma_can_ho": "A-1205", "tang": 12, "dien_tich_m2": 80.0},
    ).json()
    a2 = tc.post(
        "/api/v1/can-ho",
        headers=_h(tt_tok),
        json={"ma_can_ho": "A-1206", "tang": 12, "dien_tich_m2": 60.0},
    ).json()

    hk1 = tc.post(
        "/api/v1/ho-khau",
        headers=_h(tt_tok),
        json={
            "can_ho_id": a1["id"],
            "ngay_lap": "2026-01-01",
            "chu_ho": {
                "ho_ten": "Trần Quốc Bảo",
                "ngay_sinh": "1988-05-12",
                "gioi_tinh": "NAM",
                "email_lien_he": "bao@example.local",
            },
        },
    ).json()
    tc.post(
        "/api/v1/ho-khau",
        headers=_h(tt_tok),
        json={
            "can_ho_id": a2["id"],
            "ngay_lap": "2026-01-01",
            "chu_ho": {"ho_ten": "Lê Minh Châu", "ngay_sinh": "1991-02-02", "gioi_tinh": "NU"},
        },
    )

    # 1. UC11: Manual vehicle registration + import 02_PhuongTien.xlsx
    veh1 = tc.post(
        "/api/v1/phuong-tien",
        headers=_h(kt_tok),
        json={
            "ho_khau_id": hk1["id"],
            "loai_xe": "XE_MAY",
            "bien_so": "29E2-555.66",
            "ngay_bat_dau": str(date(2026, 11, 1)),
        },
    )
    assert veh1.status_code == 201

    veh_tpl = Path(__file__).resolve().parents[3] / "templates/migration/02_PhuongTien.xlsx"
    imp_v = tc.post(
        "/api/v1/phuong-tien/import?dry_run=false",
        headers=_h(kt_tok),
        files={
            "file": (
                "v.xlsx",
                veh_tpl.read_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert imp_v.status_code == 200
    assert imp_v.json()["committed"] is True
    assert imp_v.json()["imported_count"] == 2  # 1 XE_MAY + 1 O_TO from template

    # Cancel first manual vehicle
    assert (
        tc.patch(f"/api/v1/phuong-tien/{veh1.json()['id']}", headers=_h(kt_tok)).status_code == 200
    )

    # 2. UC12: Download meter template + import + manual upsert
    m_tpl = tc.get("/api/v1/chi-so/template", headers=_h(kt_tok))
    assert m_tpl.status_code == 200
    imp_m = tc.post(
        "/api/v1/chi-so/import?dry_run=false",
        headers=_h(kt_tok),
        files={
            "file": (
                "m.xlsx",
                m_tpl.content,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert imp_m.status_code == 200
    assert imp_m.json()["imported_count"] == 3

    # Update DIEN reading for A-1205 2026-11 to 1200 -> 1320 (120 kWh)
    assert (
        tc.post(
            "/api/v1/chi-so",
            headers=_h(kt_tok),
            json={
                "can_ho_id": a1["id"],
                "ky_thang": "2026-11",
                "loai_dich_vu": "DIEN",
                "chi_so_cu": 1200,
                "chi_so_moi": 1320,
            },
        ).status_code
        == 201
    )

    # 3. Create vehicle & tiered electric fees, open 2026-11 period -> auto calculates A-1205
    f_veh = tc.post(
        "/api/v1/khoan-thu",
        headers=_h(kt_tok),
        json={
            "ten_khoan_thu": "Phí gửi xe tháng",
            "loai": "BAT_BUOC",
            "cach_tinh": "THEO_XE",
            "don_gia_mac_dinh": 0,
            "tiers": [
                {"doi_tuong": "XE_MAY", "bac_tu": 0, "don_gia": 100000},
                {"doi_tuong": "O_TO", "bac_tu": 0, "don_gia": 1200000},
            ],
        },
    ).json()
    f_elec = tc.post(
        "/api/v1/khoan-thu",
        headers=_h(kt_tok),
        json={
            "ten_khoan_thu": "Tiền điện sinh hoạt",
            "loai": "BAT_BUOC",
            "cach_tinh": "THEO_CHI_SO",
            "loai_dich_vu": "DIEN",
            "don_gia_mac_dinh": 0,
            "tiers": [
                {"bac_tu": 0, "bac_den": 50, "don_gia": 1800},
                {"bac_tu": 50, "bac_den": 100, "don_gia": 2000},
                {"bac_tu": 100, "bac_den": None, "don_gia": 2500},
            ],
        },
    ).json()

    dot = tc.post(
        "/api/v1/dot-thu",
        headers=_h(kt_tok),
        json={
            "ten_dot": "Đợt thu 11/2026",
            "ky_thang": "2026-11",
            "ngay_bat_dau": "2026-11-01",
            "han_nop": "2026-11-25",
            "khoan_thu_ids": [f_veh["id"], f_elec["id"]],
        },
    ).json()
    dot_id = dot["dot_thu"]["id"]

    # Check A-1205 debts: 1 XE_MAY + 1 O_TO = 1,300,000; 120 kWh elec = 240,000
    hk1_debt = tc.get(f"/api/v1/cong-no/ho-khau/{hk1['id']}", headers=_h(kt_tok)).json()
    assert hk1_debt["total_remaining"] == 1_300_000 + 240_000

    # 4. UC20: Opening debt import from 03_CongNo_TonDauKy.xlsx
    od_tpl = Path(__file__).resolve().parents[3] / "templates/migration/03_CongNo_TonDauKy.xlsx"
    imp_od = tc.post(
        "/api/v1/dot-thu/import-ton-dau-ky?dry_run=false",
        headers=_h(kt_tok),
        files={
            "file": (
                "od.xlsx",
                od_tpl.read_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert imp_od.status_code == 200
    assert imp_od.json()["committed"] is True

    # 5. UC13: Outbox debt reminder with mocked EmailSenderPort
    sender = _RecordingEmailSender(should_fail=False)
    app.state.email_sender_override = sender
    rem = tc.post(f"/api/v1/dot-thu/{dot_id}/nhac-no", headers=_h(kt_tok))
    assert rem.status_code == 200
    assert rem.json()["queued"] == 1
    assert rem.json()["skipped_no_email"] == 0  # HK-A-1206 had 0 vehicle & 0 electric -> 0 debt

    hist = tc.get(f"/api/v1/dot-thu/{dot_id}/nhac-no", headers=_h(kt_tok))
    assert hist.status_code == 200
    assert len(hist.json()) == 1
    assert hist.json()[0]["trang_thai"] == "THANH_CONG"
    assert len(sender.sent) == 1

    # 6. UC14 & UC16: Stats & Excel/PDF exports
    stats = tc.get("/api/v1/thong-ke/thu-phi", headers=_h(kt_tok))
    assert stats.status_code == 200
    assert stats.json()["total_due"] == 1_540_000 + 450_000

    xlsx_resp = tc.get("/api/v1/bao-cao/thu-phi.xlsx", headers=_h(kt_tok))
    assert xlsx_resp.status_code == 200
    assert len(xlsx_resp.content) > 1000

    pdf_resp = tc.get("/api/v1/bao-cao/thu-phi.pdf", headers=_h(kt_tok))
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")

    res_xlsx = tc.get("/api/v1/bao-cao/dan-cu.xlsx", headers=_h(tt_tok))
    assert res_xlsx.status_code == 200
    assert len(res_xlsx.content) > 1000
    # SoD: KE_TOAN blocked from resident census export
    assert tc.get("/api/v1/bao-cao/dan-cu.xlsx", headers=_h(kt_tok)).status_code == 403
