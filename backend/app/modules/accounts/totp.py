"""TOTP (RFC 6238) from a stored secret. The secret stays on the server; only the current code leaves it."""

import base64
import binascii
import hashlib
import hmac
import struct
import time
from urllib.parse import parse_qs, urlparse

PERIOD = 30
DIGITS = 6


def normalize(raw: str) -> str:
    """Canonical base32 from what people paste: `abcd efgh`, or a whole `otpauth://` link. Else ValueError."""
    value = raw.strip()
    if value.lower().startswith("otpauth://"):
        value = parse_qs(urlparse(value).query).get("secret", [""])[0]
    value = value.replace(" ", "").replace("-", "").upper().rstrip("=")
    try:
        if not base64.b32decode(value + "=" * (-len(value) % 8)):
            raise ValueError
    except (binascii.Error, ValueError):
        # says nothing about the value: it is a secret, even when malformed
        raise ValueError("This is not a valid 2FA secret") from None
    return value


def code_at(secret: str, at: float | None = None) -> tuple[str, int]:
    """The code for a moment, and the seconds it stays valid."""
    now = time.time() if at is None else at
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", int(now // PERIOD)), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10**DIGITS).zfill(DIGITS), PERIOD - int(now % PERIOD)
