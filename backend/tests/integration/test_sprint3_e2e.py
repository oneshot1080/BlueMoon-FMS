import os
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient

from alembic import command
from app.bootstrap import build_container
from app.config.settings import Settings
from app.main import app
from app.seed import seed_session

TEST_PG_URL = os.getenv("BLUEMOON_INTEGRATION_DB_URL")

pytestmark = pytest.mark.skipif(
    not TEST_PG_URL,
    reason="Set BLUEMOON_INTEGRATION_DB_URL to run PostgreSQL 16 integration tests.",
)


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
    with TestClient(app) as tc:
        yield tc, container


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_sprint3_billing_periods_snapshot_partial_idempotency_and_cancel_e2e(client) -> None:
    tc, _container = client

    admin_tok = tc.post(
        "/api/v1/auth/jwt/login",
        json={"email": "admin@bluemoon-fms.local", "password": "BlueMoon@Admin2026!"},
    ).json()["access_token"]

    for email, name, role in [
        ("tt3@bluemoon-fms.local", "Tổ trưởng 3", "TO_TRUONG"),
        ("kt3@bluemoon-fms.local", "Kế toán 3", "KE_TOAN"),
    ]:
        assert (
            tc.post(
                "/api/v1/admin/users",
                headers=_h(admin_tok),
                json={"email": email, "password": "UserPass123", "ho_ten": name, "vai_tro": role},
            ).status_code
            == 201
        )

    tt_tok = tc.post(
        "/api/v1/auth/jwt/login",
        json={"email": "tt3@bluemoon-fms.local", "password": "UserPass123"},
    ).json()["access_token"]
    kt_tok = tc.post(
        "/api/v1/auth/jwt/login",
        json={"email": "kt3@bluemoon-fms.local", "password": "UserPass123"},
    ).json()["access_token"]

    # SoD BR06: TO_TRUONG blocked from billing endpoints
    assert tc.get("/api/v1/khoan-thu", headers=_h(tt_tok)).status_code == 403
    assert tc.get("/api/v1/dot-thu", headers=_h(tt_tok)).status_code == 403

    # Setup 2 apartments & 2 active households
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
            "chu_ho": {"ho_ten": "Trần Quốc Bảo", "ngay_sinh": "1988-05-12", "gioi_tinh": "NAM"},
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

    # 1. UC08: Configure fees
    f_mgmt = tc.post(
        "/api/v1/khoan-thu",
        headers=_h(kt_tok),
        json={
            "ten_khoan_thu": "Phí quản lý chung cư",
            "loai": "BAT_BUOC",
            "cach_tinh": "THEO_M2",
            "don_gia_mac_dinh": 7000,
            "don_vi": "VNĐ/m2",
        },
    )
    assert f_mgmt.status_code == 201
    f_fixed = tc.post(
        "/api/v1/khoan-thu",
        headers=_h(kt_tok),
        json={
            "ten_khoan_thu": "Phí vệ sinh định kỳ",
            "loai": "BAT_BUOC",
            "cach_tinh": "CO_DINH",
            "don_gia_mac_dinh": 100000,
            "don_vi": "VNĐ/hộ",
        },
    )
    assert f_fixed.status_code == 201
    f_vol = tc.post(
        "/api/v1/khoan-thu",
        headers=_h(kt_tok),
        json={
            "ten_khoan_thu": "Quỹ khuyến học",
            "loai": "TU_NGUYEN",
            "cach_tinh": "TU_NGUYEN",
            "don_gia_mac_dinh": 0,
            "don_vi": "VNĐ",
        },
    )
    assert f_vol.status_code == 201

    kt_mgmt_id = f_mgmt.json()["id"]
    kt_fixed_id = f_fixed.json()["id"]
    kt_vol_id = f_vol.json()["id"]

    # 2. UC09: Create Period 1 -> snapshots 7000/m2, voluntary produces 0 debts (BR03)
    dot1 = tc.post(
        "/api/v1/dot-thu",
        headers=_h(kt_tok),
        json={
            "ten_dot": "Đợt thu tháng 11/2026",
            "ky_thang": "2026-11",
            "ngay_bat_dau": "2026-11-01",
            "han_nop": "2026-11-25",
            "khoan_thu_ids": [kt_mgmt_id, kt_fixed_id, kt_vol_id],
        },
    )
    assert dot1.status_code == 201
    assert dot1.json()["created_debts"] == 4  # 2 households x 2 mandatory items
    dot1_id = dot1.json()["dot_thu"]["id"]

    # Update management fee price 7000 -> 9000; Period 1 debts stay immutable (BR07)
    assert (
        tc.patch(
            f"/api/v1/khoan-thu/{kt_mgmt_id}",
            headers=_h(kt_tok),
            json={"don_gia_mac_dinh": 9000},
        ).status_code
        == 200
    )

    dot1_detail = tc.get(f"/api/v1/dot-thu/{dot1_id}", headers=_h(kt_tok)).json()
    snap_mgmt = next(i for i in dot1_detail["items"] if i["khoan_thu_id"] == kt_mgmt_id)
    assert snap_mgmt["don_gia_ap_dung"] == 7000

    # Create Period 2 (T12/2026) using new price 9000/m2 -> 80*9000 + 100000 = 820000
    dot2 = tc.post(
        "/api/v1/dot-thu",
        headers=_h(kt_tok),
        json={
            "ten_dot": "Đợt thu tháng 12/2026",
            "ky_thang": "2026-12",
            "ngay_bat_dau": "2026-12-01",
            "han_nop": "2026-12-25",
            "khoan_thu_ids": [kt_mgmt_id, kt_fixed_id],
        },
    ).json()
    dot2_id = dot2["dot_thu"]["id"]

    debts_before = tc.get(
        f"/api/v1/cong-no/ho-khau/{hk1['id']}?dot_thu_id={dot2_id}", headers=_h(kt_tok)
    )
    assert debts_before.status_code == 200
    assert debts_before.json()["total_remaining"] == 660000 + 820000
    assert len(debts_before.json()["previous_debts"]) == 2

    # 3. UC10: Partial payment (700k mandatory + 200k voluntary) with Idempotency-Key
    pay_payload = {
        "dot_thu_id": dot2_id,
        "ho_khau_id": hk1["id"],
        "so_tien_nop_bat_buoc": 700000,
        "hinh_thuc_nop": "CHUYEN_KHOAN",
        "voluntary_items": [{"khoan_thu_id": kt_vol_id, "so_tien": 200000}],
    }
    pt1 = tc.post(
        "/api/v1/phieu-thu",
        headers={**_h(kt_tok), "Idempotency-Key": "idem-sprint3-001"},
        json=pay_payload,
    )
    assert pt1.status_code == 201
    assert pt1.json()["tong_tien_nop"] == 900000
    pt_id = pt1.json()["id"]

    # Retry with same Idempotency-Key -> returns same receipt without double deduction
    pt_retry = tc.post(
        "/api/v1/phieu-thu",
        headers={**_h(kt_tok), "Idempotency-Key": "idem-sprint3-001"},
        json=pay_payload,
    )
    assert pt_retry.status_code == 201
    assert pt_retry.json()["id"] == pt_id

    # Verify Period 1 cleared (660k) + Period 2 partial (40k) -> 780k left
    debts_mid = tc.get(
        f"/api/v1/cong-no/ho-khau/{hk1['id']}?dot_thu_id={dot2_id}", headers=_h(kt_tok)
    ).json()
    assert debts_mid["total_remaining"] == 780000
    assert debts_mid["previous_debts"] == []

    # Fetch printable receipt detail
    detail = tc.get(f"/api/v1/phieu-thu/{pt_id}", headers=_h(kt_tok))
    assert detail.status_code == 200
    assert detail.json()["ten_chu_ho"] == "Trần Quốc Bảo"
    assert len(detail.json()["chi_tiet"]) == 4  # 2 dot1 + 1 dot2 + 1 voluntary

    # 4. UC19: Cancel receipt -> reverses mandatory debts cleanly (BR04)
    cancel = tc.post(
        f"/api/v1/phieu-thu/{pt_id}/huy",
        headers=_h(kt_tok),
        json={"ly_do_huy": "Nhập nhầm căn hộ nộp tiền"},
    )
    assert cancel.status_code == 200
    assert cancel.json()["trang_thai"] == "DA_HUY"

    debts_restored = tc.get(
        f"/api/v1/cong-no/ho-khau/{hk1['id']}?dot_thu_id={dot2_id}", headers=_h(kt_tok)
    ).json()
    assert debts_restored["total_remaining"] == 1480000

    # 5. Lock Period 1 -> blocks new receipt in locked period
    assert tc.post(f"/api/v1/dot-thu/{dot1_id}/khoa", headers=_h(kt_tok)).status_code == 200
    blocked_pt = tc.post(
        "/api/v1/phieu-thu",
        headers=_h(kt_tok),
        json={
            "dot_thu_id": dot1_id,
            "ho_khau_id": hk1["id"],
            "so_tien_nop_bat_buoc": 100000,
            "hinh_thuc_nop": "TIEN_MAT",
        },
    )
    assert blocked_pt.status_code == 409
