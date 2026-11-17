import base64
import os

import pytest

from app.shared.adapters.crypto.aes_hmac import AesHmacCccdCrypto
from app.shared.domain.exceptions import ValidationError
from app.shared.domain.money import Money
from app.shared.domain.pii_masker import mask_cccd, mask_cccd_from_last4, scrub_pii_text


def test_money_arithmetic_exact_vnd() -> None:
    a = Money(125_000)
    b = Money(75_000)
    assert (a + b).amount == 200_000
    assert (a - b).amount == 50_000
    assert Money.from_decimal("78.55").amount == 79
    with pytest.raises(ValueError):
        Money(-1)
    with pytest.raises(ValueError):
        _ = b - a


def test_pii_masking_and_log_scrubbing() -> None:
    assert mask_cccd("001099012345") == "********2345"
    assert mask_cccd(None) is None
    assert mask_cccd_from_last4("2345") == "********2345"
    raw = "User 001099012345 logged in with Bearer eyJhbGci.eyJzdWIi.sig123"
    scrubbed = scrub_pii_text(raw)
    assert "001099012345" not in scrubbed
    assert "eyJhbGci" not in scrubbed
    assert "[REDACTED_CCCD]" in scrubbed
    assert "[REDACTED_JWT]" in scrubbed


def test_aes_hmac_cccd_roundtrip() -> None:
    enc_k = base64.urlsafe_b64encode(os.urandom(32)).decode()
    hmac_k = base64.urlsafe_b64encode(os.urandom(32)).decode()
    crypto = AesHmacCccdCrypto(enc_key_b64=enc_k, hmac_key_b64=hmac_k)

    ct, digest, last4 = crypto.encrypt("001099012345")
    assert ct.startswith("v1:")
    assert len(digest) == 64
    assert last4 == "2345"
    assert crypto.decrypt(ct) == "001099012345"
    assert crypto.compute_hmac("001099012345") == digest

    with pytest.raises(ValidationError):
        crypto.encrypt("12345")
