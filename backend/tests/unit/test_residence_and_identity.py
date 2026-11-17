from datetime import UTC, datetime, timedelta

import pytest

from app.modules.identity.domain.session_policy import (
    check_login_lockout,
    is_session_valid,
    validate_password_strength,
)
from app.modules.residence.domain.rules import (
    ensure_split_target_apartment_available,
    generate_household_code,
)
from app.shared.domain.exceptions import ConflictError, ForbiddenError, ValidationError
from app.shared.domain.pii_masker import sanitize_audit_payload


def test_household_code_and_split_rule() -> None:
    assert generate_household_code("A-1205", 0) == "HK-A-1205"
    assert generate_household_code("A-1205", 1) == "HK-A-1205-2"
    ensure_split_target_apartment_available(False)
    with pytest.raises(ConflictError):
        ensure_split_target_apartment_available(True)


def test_session_idle_timeout_and_lockout() -> None:
    now = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)
    assert is_session_valid(
        last_activity_at=now - timedelta(minutes=25),
        expires_at=now + timedelta(hours=5),
        revoked_at=None,
        idle_timeout_minutes=30,
        now=now,
    )
    assert not is_session_valid(
        last_activity_at=now - timedelta(minutes=31),
        expires_at=now + timedelta(hours=5),
        revoked_at=None,
        idle_timeout_minutes=30,
        now=now,
    )
    assert not is_session_valid(
        last_activity_at=now,
        expires_at=now + timedelta(hours=5),
        revoked_at=now - timedelta(seconds=1),
        idle_timeout_minutes=30,
        now=now,
    )
    with pytest.raises(ForbiddenError):
        check_login_lockout(locked_until=now + timedelta(minutes=10), now=now)


def test_password_strength_and_audit_sanitization() -> None:
    validate_password_strength("StrongPass1")
    with pytest.raises(ValidationError):
        validate_password_strength("weakpass")

    sanitized = sanitize_audit_payload(
        {"so_cccd": "001099012345", "password": "secret", "note": "CCCD 001099012345"}
    )
    assert sanitized == {
        "so_cccd": "********2345",
        "password": "[REDACTED]",
        "note": "CCCD [REDACTED_CCCD]",
    }
