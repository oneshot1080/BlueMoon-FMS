import pytest

from app.modules.billing.application.use_cases import (
    TierInput,
    _validate_fee_config,
    _validate_tiers,
)
from app.shared.domain.exceptions import ValidationError


def test_fee_config_and_tier_validation() -> None:
    _validate_fee_config(
        loai="BAT_BUOC", cach_tinh="THEO_M2", loai_dich_vu=None, don_gia_mac_dinh=7000
    )
    _validate_fee_config(
        loai="BAT_BUOC", cach_tinh="THEO_CHI_SO", loai_dich_vu="DIEN", don_gia_mac_dinh=0
    )
    _validate_fee_config(
        loai="TU_NGUYEN", cach_tinh="TU_NGUYEN", loai_dich_vu=None, don_gia_mac_dinh=0
    )

    with pytest.raises(ValidationError):
        _validate_fee_config(
            loai="TU_NGUYEN", cach_tinh="CO_DINH", loai_dich_vu=None, don_gia_mac_dinh=50000
        )

    with pytest.raises(ValidationError):
        _validate_fee_config(
            loai="BAT_BUOC", cach_tinh="THEO_CHI_SO", loai_dich_vu=None, don_gia_mac_dinh=0
        )

    _validate_tiers([TierInput(doi_tuong=None, bac_tu=0, bac_den=50, don_gia=1806)])
    with pytest.raises(ValidationError):
        _validate_tiers([TierInput(doi_tuong=None, bac_tu=100, bac_den=50, don_gia=2000)])
