"""Auth dependency and at-rest encryption for secrets.

python -m app.core.security keygen   # print a new Fernet key  (XENMETA_SECRET_KEY)
python -m app.core.security token    # print a new API token   (XENMETA_API_TOKEN)
"""

import hmac
import logging
import os
import secrets
import sys
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings

log = logging.getLogger(__name__)

ENC_PREFIX = "enc:v1:"

_bearer = HTTPBearer(auto_error=False)


def require_auth(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    settings: Settings = Depends(get_settings),
) -> None:
    """Constant-time bearer check. No-op when no token is configured (local only — production refuses to start)."""
    expected = settings.api_token.get_secret_value()
    if not expected:
        return
    given = creds.credentials if creds else ""
    if not hmac.compare_digest(given.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unauthorized", headers={"WWW-Authenticate": "Bearer"})


# ---- encryption ----


def _key_from_file(settings: Settings) -> bytes:
    path = settings.resolved_secret_key_file
    if path.exists():
        return path.read_bytes().strip()
    if not settings.can_autogen_secret:
        raise RuntimeError(f"Secret key file {path} not found and auto-generation is disabled")
    key = Fernet.generate_key()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # owner-only
    except FileExistsError:  # another replica/process won the race — use its key
        return path.read_bytes().strip()
    with os.fdopen(fd, "wb") as f:
        f.write(key)
    log.warning("Generated a new secret key at %s — back it up, encrypted data is unreadable without it", path)
    return key


@lru_cache
def _fernet() -> Fernet:
    settings = get_settings()
    key = settings.secret_key.get_secret_value().encode() or _key_from_file(settings)
    return Fernet(key)


def encrypt(plain: str) -> str:
    return ENC_PREFIX + _fernet().encrypt(plain.encode()).decode()


def decrypt(stored: str) -> str:
    if not stored.startswith(ENC_PREFIX):
        return stored  # legacy plaintext row; re-encrypted by migration 0002
    try:
        return _fernet().decrypt(stored[len(ENC_PREFIX) :].encode()).decode()
    except InvalidToken as e:
        raise ValueError("Cannot decrypt secret — wrong XENMETA_SECRET_KEY?") from e


def is_encrypted(stored: str) -> bool:
    return stored.startswith(ENC_PREFIX)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "keygen":
        print(Fernet.generate_key().decode())
    elif cmd == "token":
        print(secrets.token_urlsafe(32))
    else:
        print(__doc__)
