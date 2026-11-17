import re

_CCCD_DIGITS_RE = re.compile(r"\b\d{12}\b")
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+")


def mask_cccd(cccd: str | None) -> str | None:
    """Fail-safe masking: always returns ********1234 unless explicitly unmasked for TO_TRUONG."""
    if not cccd:
        return None
    cleaned = cccd.strip()
    if len(cleaned) <= 4:
        return "*" * len(cleaned)
    return ("*" * (len(cleaned) - 4)) + cleaned[-4:]


def mask_cccd_from_last4(last4: str | None) -> str | None:
    """Format masked CCCD directly from stored 4 trailing digits without decrypting."""
    if not last4:
        return None
    return f"********{last4}"


def scrub_pii_text(text: str) -> str:
    """Redact potential 12-digit CCCD numbers and JWT bearer tokens before logging."""
    scrubbed = _CCCD_DIGITS_RE.sub("[REDACTED_CCCD]", text)
    scrubbed = _BEARER_RE.sub(r"\1[REDACTED_JWT]", scrubbed)
    return scrubbed


_SENSITIVE_KEYS = frozenset(
    {"so_cccd", "so_cccd_khach", "password", "hashed_password", "token", "jwt"}
)


def sanitize_audit_payload(data: object) -> object:
    """Recursively mask CCCD/passwords inside JSONB audit payloads before persisting."""
    if isinstance(data, dict):
        result: dict[str, object] = {}
        for k, v in data.items():
            key_lower = str(k).lower()
            if any(sk in key_lower for sk in _SENSITIVE_KEYS):
                if "cccd" in key_lower and isinstance(v, str):
                    result[k] = mask_cccd(v)
                else:
                    result[k] = "[REDACTED]"
            else:
                result[k] = sanitize_audit_payload(v)
        return result
    if isinstance(data, list):
        return [sanitize_audit_payload(item) for item in data]
    if isinstance(data, str):
        return scrub_pii_text(data)
    return data
