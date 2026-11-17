import re
from datetime import UTC, datetime, timedelta

from app.shared.domain.exceptions import ForbiddenError, ValidationError

VALID_ROLES = frozenset({"ADMIN", "TO_TRUONG", "KE_TOAN"})
_UPPER_RE = re.compile(r"[A-Z]")
_LOWER_RE = re.compile(r"[a-z]")
_DIGIT_RE = re.compile(r"\d")


def is_session_valid(
    *,
    last_activity_at: datetime,
    expires_at: datetime,
    revoked_at: datetime | None,
    idle_timeout_minutes: int = 30,
    now: datetime | None = None,
) -> bool:
    """Check whether PHIEN_DANG_NHAP is still active under idle timeout and revocation rules."""
    current = now or datetime.now(UTC)
    if revoked_at is not None:
        return False
    if current >= expires_at:
        return False
    if current - last_activity_at > timedelta(minutes=idle_timeout_minutes):
        return False
    return True


def should_touch_activity(
    *, last_activity_at: datetime, min_interval_seconds: int = 120, now: datetime | None = None
) -> bool:
    current = now or datetime.now(UTC)
    return (current - last_activity_at) >= timedelta(seconds=min_interval_seconds)


def check_login_lockout(*, locked_until: datetime | None, now: datetime | None = None) -> None:
    current = now or datetime.now(UTC)
    if locked_until is not None and current < locked_until:
        raise ForbiddenError("Tài khoản tạm khóa 15 phút do đăng nhập sai quá 5 lần.")


def validate_password_strength(password: str) -> None:
    """Enforce strong password rules for UC02 and UC03."""
    if len(password) < 8:
        raise ValidationError("Mật khẩu phải có ít nhất 8 ký tự.")
    if not (
        _UPPER_RE.search(password) and _LOWER_RE.search(password) and _DIGIT_RE.search(password)
    ):
        raise ValidationError("Mật khẩu phải bao gồm chữ hoa, chữ thường và chữ số.")
