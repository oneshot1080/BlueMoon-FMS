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
