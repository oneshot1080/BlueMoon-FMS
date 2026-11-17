from app.shared.domain.exceptions import ConflictError


def generate_household_code(ma_can_ho: str, existing_count_for_apartment: int) -> str:
    """Generate HK-<ma_can_ho> for first household, HK-<ma_can_ho>-<seq> for subsequent owners."""
    if existing_count_for_apartment <= 0:
        return f"HK-{ma_can_ho}"
    return f"HK-{ma_can_ho}-{existing_count_for_apartment + 1}"


def ensure_split_target_apartment_available(target_has_active_household: bool) -> None:
    """Enforce BR01 during TACH_HO: target apartment cannot already have an active household."""
    if target_has_active_household:
        raise ConflictError(
            "Căn hộ đích đã có hộ khẩu đang hiệu lực (BR01). Không thể tách hộ vào căn hộ này."
        )
