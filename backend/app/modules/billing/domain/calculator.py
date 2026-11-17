from dataclasses import dataclass
from decimal import Decimal

from app.shared.domain.exceptions import ValidationError
from app.shared.domain.money import Money


@dataclass(frozen=True)
class PriceTier:
    """Single tier/item configuration (vehicle type, Internet package, or kWh/m3 bracket)."""

    doi_tuong: str | None
    bac_tu: int
    bac_den: int | None
    don_gia: int


def calculate_by_area(*, dien_tich_m2: Decimal, don_gia_m2: int) -> Money:
    """Calculate THEO_M2 fee rounded to nearest VNĐ."""
    if dien_tich_m2 <= 0:
        raise ValidationError("Diện tích căn hộ phải lớn hơn 0 m2.")
    return Money(don_gia_m2).multiply(dien_tich_m2)


def calculate_by_vehicles(*, vehicle_counts: dict[str, int], tiers: list[PriceTier]) -> Money:
    """Calculate THEO_XE fee across vehicle types (XE_MAY, O_TO, XE_DIEN)."""
    price_map = {t.doi_tuong: t.don_gia for t in tiers if t.doi_tuong}
    total = Money(0)
    for loai_xe, count in vehicle_counts.items():
        if count < 0:
            raise ValidationError("Số lượng phương tiện không được âm.")
        if count == 0:
            continue
        if loai_xe not in price_map:
            raise ValidationError(f"Chưa cấu hình đơn giá cho loại xe '{loai_xe}'.")
        total = total + Money(price_map[loai_xe] * count)
    return total


def calculate_by_meter(
    *,
    chi_so_cu: int,
    chi_so_moi: int,
    don_gia_mac_dinh: int,
    tiers: list[PriceTier],
    goi_cuoc: str | None = None,
) -> Money:
    """Calculate THEO_CHI_SO fee: Internet fixed package, flat rate, or tiered brackets."""
    if goi_cuoc:
        pkg_map = {t.doi_tuong: t.don_gia for t in tiers if t.doi_tuong}
        if goi_cuoc not in pkg_map:
            raise ValidationError(f"Không tìm thấy bảng giá cho gói cước '{goi_cuoc}'.")
        return Money(pkg_map[goi_cuoc])

    if chi_so_moi < chi_so_cu:
        raise ValidationError("Chỉ số mới không được nhỏ hơn chỉ số cũ.")
    usage = chi_so_moi - chi_so_cu

    bracket_tiers = sorted([t for t in tiers if t.doi_tuong is None], key=lambda x: x.bac_tu)
    if not bracket_tiers:
        return Money(usage * don_gia_mac_dinh)

    total = Money(0)
    remaining = usage
    prev_upper = 0
    for tier in bracket_tiers:
        if remaining <= 0:
            break
        lower = max(tier.bac_tu, prev_upper)
        if tier.bac_den is None:
            units = remaining
        else:
            capacity = max(0, tier.bac_den - lower)
            units = min(remaining, capacity)
            prev_upper = tier.bac_den
        total = total + Money(units * tier.don_gia)
        remaining -= units
    return total
