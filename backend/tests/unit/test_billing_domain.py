from decimal import Decimal

import pytest

from app.modules.billing.domain.allocator import (
    AllocationLine,
    OpenDebtItem,
    VoluntaryContributionItem,
    allocate_payment,
    reverse_payment_allocations,
)
from app.modules.billing.domain.calculator import (
    PriceTier,
    calculate_by_area,
    calculate_by_meter,
    calculate_by_vehicles,
)
from app.shared.domain.exceptions import ConflictError, ValidationError


def test_calculate_by_area_and_vehicles() -> None:
    fee = calculate_by_area(dien_tich_m2=Decimal("75.50"), don_gia_m2=8_000)
    assert fee.amount == 604_000

    tiers = [
        PriceTier(doi_tuong="XE_MAY", bac_tu=0, bac_den=None, don_gia=70_000),
        PriceTier(doi_tuong="O_TO", bac_tu=0, bac_den=None, don_gia=1_200_000),
    ]
    veh_fee = calculate_by_vehicles(vehicle_counts={"XE_MAY": 2, "O_TO": 1}, tiers=tiers)
    assert veh_fee.amount == 1_340_000


def test_calculate_by_meter_tiered_and_internet_package() -> None:
    tiers = [
        PriceTier(doi_tuong=None, bac_tu=0, bac_den=50, don_gia=1_800),
        PriceTier(doi_tuong=None, bac_tu=50, bac_den=100, don_gia=2_000),
        PriceTier(doi_tuong=None, bac_tu=100, bac_den=None, don_gia=2_500),
    ]
    # 120 kWh: 50*1800 + 50*2000 + 20*2500 = 90k + 100k + 50k = 240k
    assert (
        calculate_by_meter(chi_so_cu=100, chi_so_moi=220, don_gia_mac_dinh=0, tiers=tiers).amount
        == 240_000
    )

    inet_tiers = [PriceTier(doi_tuong="GOI_100M", bac_tu=0, bac_den=None, don_gia=220_000)]
    assert (
        calculate_by_meter(
            chi_so_cu=0, chi_so_moi=0, don_gia_mac_dinh=0, tiers=inet_tiers, goi_cuoc="GOI_100M"
        ).amount
        == 220_000
    )


def test_allocate_partial_old_debt_plus_voluntary_and_reverse() -> None:
    debts = [
        OpenDebtItem(
            cong_no_id=10,
            dot_thu_id=1,
            khoan_thu_id=1,
            so_tien_phai_nop=500_000,
            so_tien_da_nop=200_000,
            is_dot_locked=False,
        ),
        OpenDebtItem(
            cong_no_id=20,
            dot_thu_id=2,
            khoan_thu_id=1,
            so_tien_phai_nop=500_000,
            so_tien_da_nop=0,
            is_dot_locked=False,
        ),
    ]
    allocs, updates = allocate_payment(
        so_tien_nop_bat_buoc=450_000,
        open_debts=debts,
        voluntary_items=[VoluntaryContributionItem(khoan_thu_id=99, so_tien=100_000)],
    )
    assert len(allocs) == 3
    # 300k clears old debt #10, 150k partial on #20, 100k voluntary (cong_no_id=None)
    assert allocs[0] == AllocationLine(cong_no_id=10, khoan_thu_id=1, so_tien_phan_bo=300_000)
    assert allocs[1] == AllocationLine(cong_no_id=20, khoan_thu_id=1, so_tien_phan_bo=150_000)
    assert allocs[2] == AllocationLine(cong_no_id=None, khoan_thu_id=99, so_tien_phan_bo=100_000)

    assert updates[0].trang_thai_moi == "DA_DU"
    assert updates[1].trang_thai_moi == "NOP_MOT_PHAN"
    assert updates[1].so_tien_da_nop_moi == 150_000

    # Cancel receipt (UC19): reverses mandatory debts and safely skips voluntary item
    current_map = {
        10: OpenDebtItem(10, 1, 1, 500_000, 500_000, False),
        20: OpenDebtItem(20, 2, 1, 500_000, 150_000, False),
    }
    rev = reverse_payment_allocations(receipt_lines=allocs, current_debts=current_map)
    assert len(rev) == 2
    assert rev[0].so_tien_da_nop_moi == 200_000
    assert rev[0].trang_thai_moi == "NOP_MOT_PHAN"
    assert rev[1].so_tien_da_nop_moi == 0
    assert rev[1].trang_thai_moi == "CHUA_NOP"


def test_overpayment_and_locked_period_rejected() -> None:
    locked = [OpenDebtItem(1, 1, 1, 100_000, 0, is_dot_locked=True)]
    with pytest.raises(ConflictError):
        allocate_payment(so_tien_nop_bat_buoc=50_000, open_debts=locked)

    open_d = [OpenDebtItem(1, 1, 1, 100_000, 0, is_dot_locked=False)]
    with pytest.raises(ValidationError):
        allocate_payment(so_tien_nop_bat_buoc=150_000, open_debts=open_d)
