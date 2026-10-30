"""License key format: XENM-XXXXX-XXXXX-XXXXX-XXXXX

20 symbols of Crockford base32 (no I, L, O, U) = 100 bits of randomness — impossible to guess, so the
DB only needs a fast SHA-256 of the normalized key. Input is forgiving: case, spaces, dashes and
look-alikes (O→0, I/L→1) are normalized before hashing.
"""

import hashlib
import secrets

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
PREFIX = "XENM"
GROUPS, GROUP_LEN = 4, 5
_LOOKALIKES = str.maketrans({"O": "0", "I": "1", "L": "1", "U": "V"})


def generate() -> str:
    body = "".join(secrets.choice(ALPHABET) for _ in range(GROUPS * GROUP_LEN))
    return "-".join([PREFIX, *(body[i : i + GROUP_LEN] for i in range(0, len(body), GROUP_LEN))])


def normalize(key: str) -> str | None:
    """→ canonical 20-char body, or None if it can't be a key."""
    s = "".join(ch for ch in key.upper() if ch.isalnum()).translate(_LOOKALIKES)
    if s.startswith(PREFIX):
        s = s[len(PREFIX) :]
    if len(s) != GROUPS * GROUP_LEN or any(ch not in ALPHABET for ch in s):
        return None
    return s


def hash_key(body: str) -> str:
    return hashlib.sha256(f"{PREFIX}:{body}".encode()).hexdigest()


def display_prefix(key: str) -> str:
    """Safe to show in lists: XENM-AB12C-…"""
    return key[: len(PREFIX) + 1 + GROUP_LEN] + "-…"
