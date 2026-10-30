import hashlib
import secrets


def new_token(nbytes: int = 32) -> tuple[str, str]:
    """→ (plaintext for the client, sha256 hex for the DB). 256 bits: unguessable, so a fast hash is fine."""
    plain = secrets.token_urlsafe(nbytes)
    return plain, hash_token(plain)


def hash_token(plain: str) -> str:
    return hashlib.sha256(plain.encode()).hexdigest()
