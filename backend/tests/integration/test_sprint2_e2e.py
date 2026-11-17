import os
from datetime import date, timedelta
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select

from alembic import command
from app.bootstrap import build_container
from app.config.settings import Settings
from app.main import app
from app.modules.residence.adapters.outbound.models import NhanKhauORM, TamTruTamVangORM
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


def test_sprint2_residents_temp_stats_and_excel_import_e2e(client) -> None:
    tc, container = client

    admin_token = tc.post(
        "/api/v1/auth/jwt/login",
        json={"email": "admin@bluemoon-fms.local", "password": "BlueMoon@Admin2026!"},
    ).json()["access_token"]

    assert (
        tc.post(
            "/api/v1/admin/users",
            headers=_h(admin_token),
            json={
                "email": "totruong2@bluemoon-fms.local",
                "password": "UserPass123",
                "ho_ten": "Tổ trưởng Sprint 2",
                "vai_tro": "TO_TRUONG",
            },
        ).status_code
        == 201
    )
    assert (
        tc.post(
            "/api/v1/admin/users",
            headers=_h(admin_token),
            json={
                "email": "ketoan2@bluemoon-fms.local",
                "password": "UserPass123",
                "ho_ten": "Kế toán Sprint 2",
                "vai_tro": "KE_TOAN",
            },
        ).status_code
        == 201
    )

    tt_token = tc.post(
        "/api/v1/auth/jwt/login",
        json={"email": "totruong2@bluemoon-fms.local", "password": "UserPass123"},
    ).json()["access_token"]
    kt_token = tc.post(
        "/api/v1/auth/jwt/login",
        json={"email": "ketoan2@bluemoon-fms.local", "password": "UserPass123"},
    ).json()["access_token"]

    # SoD checks (BR06)
    assert tc.get("/api/v1/nhan-khau", headers=_h(kt_token)).status_code == 403
    assert tc.get("/api/v1/tam-tru-vang", headers=_h(kt_token)).status_code == 403
    assert tc.get("/api/v1/thong-ke/dan-cu", headers=_h(kt_token)).status_code == 403

    # Create apartment + household
    apt = tc.post(
        "/api/v1/can-ho",
        headers=_h(tt_token),
        json={"ma_can_ho": "A-0901", "tang": 9, "dien_tich_m2": 72.0},
    ).json()
    hk = tc.post(
        "/api/v1/ho-khau",
        headers=_h(tt_token),
        json={
            "can_ho_id": apt["id"],
            "ngay_lap": "2026-01-10",
            "chu_ho": {
                "ho_ten": "Hoàng Văn Nam",
                "ngay_sinh": "1982-03-15",
                "gioi_tinh": "NAM",
                "so_cccd": "001082009911",
            },
        },
    ).json()

    # 1. UC05: Add resident + UC07 search by 4 last CCCD digits
    mem = tc.post(
        "/api/v1/nhan-khau",
        headers=_h(tt_token),
        json={
            "ho_khau_id": hk["id"],
            "ho_ten": "Hoàng Minh Anh",
            "ngay_sinh": "2012-08-20",
            "gioi_tinh": "NU",
            "so_cccd": "001312004455",
            "quan_he_chu_ho": "Con",
        },
    )
    assert mem.status_code == 201
    mem_id = mem.json()["id"]

    search_last4 = tc.get("/api/v1/nhan-khau?q=4455", headers=_h(tt_token))
    assert search_last4.status_code == 200
    assert search_last4.json()["total"] == 1
    assert search_last4.json()["items"][0]["ho_ten"] == "Hoàng Minh Anh"

    # BR02/BR05: Cannot mark active head as DA_CHUYEN_DI directly
    head_id = tc.get(f"/api/v1/ho-khau/{hk['id']}", headers=_h(tt_token)).json()["chu_ho_id"]
    assert (
        tc.patch(
            f"/api/v1/nhan-khau/{head_id}",
            headers=_h(tt_token),
            json={"trang_thai": "DA_CHUYEN_DI"},
        ).status_code
        == 422
    )

    # 2. UC06: Temp absence & Temp residence (long-term renter -> NHAN_KHAU TAM_TRU)
    today = date.today()
    tv = tc.post(
        "/api/v1/tam-tru-vang",
        headers=_h(tt_token),
        json={
            "loai": "TAM_VANG",
            "nhan_khau_id": mem_id,
            "tu_ngay": str(today),
            "den_ngay": str(today + timedelta(days=5)),
            "ly_do": "Về quê nghỉ hè",
        },
    )
    assert tv.status_code == 201
    tv_id = tv.json()["id"]

    # Member is now TAM_VANG
    nk_after_tv = tc.get("/api/v1/nhan-khau?q=4455", headers=_h(tt_token)).json()["items"][0]
    assert nk_after_tv["trang_thai"] == "TAM_VANG"

    # Renter TAM_TRU creating NHAN_KHAU
    tt_renter = tc.post(
        "/api/v1/tam-tru-vang",
        headers=_h(tt_token),
        json={
            "loai": "TAM_TRU",
            "can_ho_id": apt["id"],
            "ho_ten_khach": "Đỗ Quốc Việt",
            "so_cccd_khach": "001095007788",
            "tu_ngay": str(today),
            "den_ngay": str(today + timedelta(days=3)),
            "ly_do": "Thuê phòng dài hạn",
            "create_nhan_khau": True,
            "ngay_sinh_khach": "1995-11-11",
            "gioi_tinh_khach": "NAM",
        },
    )
    assert tt_renter.status_code == 201
    assert tt_renter.json()["nhan_khau_id"] is not None

    # Filter expiring within 7 days
    exp_list = tc.get("/api/v1/tam-tru-vang?expiring_days=7", headers=_h(tt_token))
    assert exp_list.status_code == 200
    assert exp_list.json()["total"] == 2

    # End TAM_VANG -> restores member to THUONG_TRU
    assert (
        tc.patch(
            f"/api/v1/tam-tru-vang/{tv_id}",
            headers=_h(tt_token),
            json={"trang_thai": "HET_HAN"},
        ).status_code
        == 200
    )
    nk_restored = tc.get("/api/v1/nhan-khau?q=4455", headers=_h(tt_token)).json()["items"][0]
    assert nk_restored["trang_thai"] == "THUONG_TRU"

    # Verify DB stores encrypted CCCD for TAM_TRU_TAM_VANG
    with container.session_factory() as s:
        tt_row = s.scalar(
            select(TamTruTamVangORM).where(TamTruTamVangORM.id == tt_renter.json()["id"])
        )
        assert tt_row is not None
        assert tt_row.so_cccd_khach_enc and tt_row.so_cccd_khach_enc.startswith("v1:")
        assert "001095007788" not in tt_row.so_cccd_khach_enc
        assert tt_row.so_cccd_khach_last4 == "7788"

    # 3. UC15: Demographics stats
    stats = tc.get("/api/v1/thong-ke/dan-cu", headers=_h(tt_token))
    assert stats.status_code == 200
    assert stats.json()["active_total"] == 3
    assert stats.json()["by_status"]["TAM_TRU"] == 1
    assert stats.json()["active_temp_residence"] == 1

    # 4. UC05 / UC20: Template download & Excel import (dry-run + real commit + duplicate guard)
    tpl = tc.get("/api/v1/nhan-khau/import/template?kind=residence", headers=_h(tt_token))
    assert tpl.status_code == 200
    xlsx_bytes = tpl.content

    dry = tc.post(
        "/api/v1/nhan-khau/import?dry_run=true",
        headers=_h(tt_token),
        files={
            "file": (
                "template.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert dry.status_code == 200
    assert dry.json()["committed"] is False
    assert dry.json()["errors"] == []
    assert dry.json()["created_residents"] == 3

    real = tc.post(
        "/api/v1/nhan-khau/import?dry_run=false",
        headers=_h(tt_token),
        files={
            "file": (
                "template.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert real.status_code == 200
    assert real.json()["committed"] is True
    assert real.json()["created_apartments"] == 1
    assert real.json()["created_households"] == 1
    assert real.json()["created_residents"] == 3

    # Re-importing same file rejects duplicate CCCD without partial commit
    dup_imp = tc.post(
        "/api/v1/nhan-khau/import?dry_run=false",
        headers=_h(tt_token),
        files={
            "file": (
                "template.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert dup_imp.status_code == 200
    assert dup_imp.json()["committed"] is False
    assert len(dup_imp.json()["errors"]) == 2

    with container.session_factory() as s:
        assert len(list(s.scalars(select(NhanKhauORM)))) == 6
