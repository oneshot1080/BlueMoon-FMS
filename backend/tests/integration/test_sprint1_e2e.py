import os
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select

from alembic import command
from app.bootstrap import build_container
from app.config.settings import Settings
from app.main import app
from app.modules.audit.adapters.outbound.models import NhatKyTruyCapORM
from app.modules.residence.adapters.outbound.models import NhanKhauORM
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


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_sprint1_identity_casbin_and_households_e2e(client) -> None:
    tc, container = client

    # 1. Login as seeded ADMIN
    r = tc.post(
        "/api/v1/auth/jwt/login",
        json={"email": "admin@bluemoon-fms.local", "password": "BlueMoon@Admin2026!"},
    )
    assert r.status_code == 200
    admin_token = r.json()["access_token"]

    # ADMIN cannot access TO_TRUONG household endpoints (Separation of Duties BR06)
    assert tc.get("/api/v1/ho-khau", headers=_auth_headers(admin_token)).status_code == 403

    # 2. ADMIN creates TO_TRUONG & KE_TOAN users
    r_tt = tc.post(
        "/api/v1/admin/users",
        headers=_auth_headers(admin_token),
        json={
            "email": "totruong@bluemoon-fms.local",
            "password": "UserPass123",
            "ho_ten": "Nguyễn Văn Tổ Trưởng",
            "vai_tro": "TO_TRUONG",
        },
    )
    assert r_tt.status_code == 201

    r_kt = tc.post(
        "/api/v1/admin/users",
        headers=_auth_headers(admin_token),
        json={
            "email": "ketoan@bluemoon-fms.local",
            "password": "UserPass123",
            "ho_ten": "Trần Thị Kế Toán",
            "vai_tro": "KE_TOAN",
        },
    )
    assert r_kt.status_code == 201

    # 3. Lockout after 5 failed attempts
    for idx in range(5):
        bad = tc.post(
            "/api/v1/auth/jwt/login",
            json={"email": "ketoan@bluemoon-fms.local", "password": "WrongPass1"},
        )
        assert bad.status_code == (403 if idx == 4 else 401)

    # Admin unlocks ketoan account
    kt_id = r_kt.json()["id"]
    assert (
        tc.patch(
            f"/api/v1/admin/users/{kt_id}",
            headers=_auth_headers(admin_token),
            json={"is_active": True},
        ).status_code
        == 200
    )

    # 4. Login TO_TRUONG & KE_TOAN
    tt_token = tc.post(
        "/api/v1/auth/jwt/login",
        json={"email": "totruong@bluemoon-fms.local", "password": "UserPass123"},
    ).json()["access_token"]
    kt_token = tc.post(
        "/api/v1/auth/jwt/login",
        json={"email": "ketoan@bluemoon-fms.local", "password": "UserPass123"},
    ).json()["access_token"]

    # TO_TRUONG blocked from admin endpoints
    assert tc.get("/api/v1/admin/users", headers=_auth_headers(tt_token)).status_code == 403

    # 5. TO_TRUONG creates apartments & household with encrypted CCCD
    apt1 = tc.post(
        "/api/v1/can-ho",
        headers=_auth_headers(tt_token),
        json={"ma_can_ho": "A-1205", "tang": 12, "dien_tich_m2": 75.5},
    )
    assert apt1.status_code == 201
    apt2 = tc.post(
        "/api/v1/can-ho",
        headers=_auth_headers(tt_token),
        json={"ma_can_ho": "A-1206", "tang": 12, "dien_tich_m2": 80.0},
    )
    assert apt2.status_code == 201

    hk_resp = tc.post(
        "/api/v1/ho-khau",
        headers=_auth_headers(tt_token),
        json={
            "can_ho_id": apt1.json()["id"],
            "ngay_lap": "2026-11-17",
            "ghi_chu": "Hộ chính chủ",
            "chu_ho": {
                "ho_ten": "Lê Văn An",
                "ngay_sinh": "1985-05-10",
                "gioi_tinh": "NAM",
                "so_cccd": "001085012345",
                "email_lien_he": "an@example.com",
            },
        },
    )
    assert hk_resp.status_code == 201
    assert hk_resp.json()["ma_ho_khau"] == "HK-A-1205"
    hk_id = hk_resp.json()["id"]

    # Duplicate active household on A-1205 fails (BR01)
    dup_hk = tc.post(
        "/api/v1/ho-khau",
        headers=_auth_headers(tt_token),
        json={
            "can_ho_id": apt1.json()["id"],
            "ngay_lap": "2026-11-17",
            "chu_ho": {
                "ho_ten": "Người khác",
                "ngay_sinh": "1990-01-01",
                "gioi_tinh": "NU",
            },
        },
    )
    assert dup_hk.status_code == 409

    # 6. CCCD Masking & Encryption verification (NFR02)
    detail_tt = tc.get(f"/api/v1/ho-khau/{hk_id}", headers=_auth_headers(tt_token))
    assert detail_tt.status_code == 200
    assert detail_tt.json()["nhan_khau"][0]["so_cccd"] == "001085012345"

    detail_kt = tc.get(f"/api/v1/ho-khau/{hk_id}", headers=_auth_headers(kt_token))
    assert detail_kt.status_code == 200
    assert detail_kt.json()["nhan_khau"][0]["so_cccd"] == "********2345"

    # Verify DB stores encrypted CCCD (not plaintext) and Audit Log masks CCCD
    with container.session_factory() as s:
        nk_row = s.scalar(select(NhanKhauORM))
        assert nk_row is not None
        assert nk_row.so_cccd_enc is not None and nk_row.so_cccd_enc.startswith("v1:")
        assert "001085012345" not in nk_row.so_cccd_enc
        assert nk_row.so_cccd_last4 == "2345"

        audit_rows = list(s.scalars(select(NhatKyTruyCapORM)))
        for row in audit_rows:
            if row.du_lieu_thay_doi:
                assert "001085012345" not in str(row.du_lieu_thay_doi)

    # 7. Logout revokes session immediately (UC02)
    assert tc.post("/api/v1/auth/logout", headers=_auth_headers(tt_token)).status_code == 204
    assert tc.get("/api/v1/auth/me", headers=_auth_headers(tt_token)).status_code == 401
