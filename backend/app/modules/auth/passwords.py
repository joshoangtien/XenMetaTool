"""Password hashing (argon2id, OWASP-recommended parameters) and policy."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MIN_LENGTH = 10
MAX_LENGTH = 128  # argon2 has no length limit, but unbounded input is a DoS vector

_hasher = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=2)
# verified against when the e-mail doesn't exist, so "no such user" takes as long as "wrong password"
_DUMMY = _hasher.hash("not-a-real-password-just-for-timing")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored: str | None, password: str) -> tuple[bool, bool]:
    """→ (ok, needs_rehash)."""
    try:
        _hasher.verify(stored or _DUMMY, password)
    except (VerificationError, InvalidHashError):
        return False, False
    if stored is None:
        return False, False
    return True, _hasher.check_needs_rehash(stored)


def policy_errors(password: str, email: str = "") -> list[str]:
    errors = []
    if len(password) < MIN_LENGTH:
        errors.append(f"at least {MIN_LENGTH} characters")
    if len(password) > MAX_LENGTH:
        errors.append(f"at most {MAX_LENGTH} characters")
    if len(set(password)) < 4:
        errors.append("too repetitive")
    local = email.split("@")[0].lower()
    if local and len(local) >= 4 and local in password.lower():
        errors.append("must not contain your e-mail name")
    return errors
