import re
from collections.abc import Iterable
from datetime import date

from app.shared.domain.exceptions import ConflictError, ValidationError

VALID_GENDERS = frozenset({"NAM", "NU", "KHAC"})
ACTIVE_RESIDENT_STATUSES = frozenset({"THUONG_TRU", "TAM_TRU", "TAM_VANG"})
INACTIVE_RESIDENT_STATUSES = frozenset({"DA_CHUYEN_DI", "DA_MAT"})
VALID_RESIDENT_STATUSES = ACTIVE_RESIDENT_STATUSES | INACTIVE_RESIDENT_STATUSES
VALID_TEMP_TYPES = frozenset({"TAM_TRU", "TAM_VANG"})
VALID_TEMP_STATUSES = frozenset({"HIEU_LUC", "HET_HAN", "DA_HUY"})

AGE_GROUP_ORDER = ("0-5", "6-17", "18-59", "60+")
_CCCD_12_RE = re.compile(r"^\d{12}$")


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


def validate_cccd_format(raw_cccd: str | None) -> str | None:
    """Normalize optional 12-digit CCCD or raise ValidationError when malformed."""
    if raw_cccd is None:
        return None
    cleaned = raw_cccd.strip()
    if not cleaned:
        return None
    if not _CCCD_12_RE.match(cleaned):
        raise ValidationError("Số CCCD phải gồm đúng 12 chữ số.")
    return cleaned


def validate_resident_payload(
    *,
    ho_ten: str,
    ngay_sinh: date,
    gioi_tinh: str,
    trang_thai: str,
    as_of: date | None = None,
) -> None:
    """Validate resident core fields before creation or update."""
    if len(ho_ten.strip()) < 2:
        raise ValidationError("Họ tên nhân khẩu phải có ít nhất 2 ký tự.")
    if gioi_tinh not in VALID_GENDERS:
        raise ValidationError("Giới tính không hợp lệ (NAM, NU, KHAC).")
    if trang_thai not in VALID_RESIDENT_STATUSES:
        raise ValidationError("Trạng thái cư trú không hợp lệ.")
    ref_day = as_of or date.today()
    if ngay_sinh > ref_day:
        raise ValidationError("Ngày sinh không được lớn hơn ngày hiện tại.")


def ensure_resident_status_transition_allowed(*, is_current_head: bool, target_status: str) -> None:
    """Enforce BR02 & BR05: head of household must be transferred before leaving or passing away."""
    if target_status not in VALID_RESIDENT_STATUSES:
        raise ValidationError("Trạng thái nhân khẩu không hợp lệ.")
    if is_current_head and target_status in INACTIVE_RESIDENT_STATUSES:
        raise ValidationError(
            "Nhân khẩu đang là chủ hộ hiện tại. Vui lòng đổi chủ hộ trước khi "
            "chuyển đi hoặc khai tử (BR02/BR05)."
        )


def validate_temp_residence_dates(tu_ngay: date, den_ngay: date) -> None:
    """Validate temporary residence/absence date bounds."""
    if den_ngay < tu_ngay:
        raise ValidationError("Ngày kết thúc (den_ngay) phải lớn hơn hoặc bằng ngày bắt đầu.")


def validate_temp_extension(current_trang_thai: str, tu_ngay: date, new_den_ngay: date) -> None:
    """Ensure only active temporary residence/absence records can be extended cleanly."""
    if current_trang_thai != "HIEU_LUC":
        raise ValidationError("Chỉ có thể gia hạn hồ sơ tạm trú/tạm vắng đang HIEU_LUC.")
    if new_den_ngay < tu_ngay:
        raise ValidationError("Ngày gia hạn mới không được nhỏ hơn ngày bắt đầu.")


def is_expiring_soon(den_ngay: date, *, as_of: date, within_days: int = 7) -> bool:
    """Return True if an active temp record expires between as_of and as_of + within_days."""
    delta = (den_ngay - as_of).days
    return 0 <= delta <= within_days


def classify_age_group(ngay_sinh: date, *, as_of: date) -> str:
    """Classify resident age into standard demographic reporting buckets (UC15)."""
    age = (
        as_of.year - ngay_sinh.year - ((as_of.month, as_of.day) < (ngay_sinh.month, ngay_sinh.day))
    )
    if age <= 5:
        return "0-5"
    if age <= 17:
        return "6-17"
    if age <= 59:
        return "18-59"
    return "60+"


def compute_resident_demographics(
    residents: Iterable[tuple[date, str, str]], *, as_of: date
) -> dict[str, object]:
    """Compute active resident totals by status, gender, and age group (UC15)."""
    by_status = {s: 0 for s in sorted(VALID_RESIDENT_STATUSES)}
    by_gender = {g: 0 for g in sorted(VALID_GENDERS)}
    by_age_group = {k: 0 for k in AGE_GROUP_ORDER}
    active_total = 0

    for ngay_sinh, gioi_tinh, trang_thai in residents:
        by_status[trang_thai] = by_status.get(trang_thai, 0) + 1
        if trang_thai in ACTIVE_RESIDENT_STATUSES:
            active_total += 1
            by_gender[gioi_tinh] = by_gender.get(gioi_tinh, 0) + 1
            bucket = classify_age_group(ngay_sinh, as_of=as_of)
            by_age_group[bucket] = by_age_group.get(bucket, 0) + 1

    return {
        "active_total": active_total,
        "by_status": by_status,
        "by_gender": by_gender,
        "by_age_group": by_age_group,
    }
