import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, String, TypeDecorator

from app.core import security


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class UTCDateTime(TypeDecorator):
    """SQLite drops tzinfo; re-attach UTC on read so the API always emits UTC (`...Z`)."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC).replace(tzinfo=None) if value and value.tzinfo else value

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value else value


class EncryptedStr(TypeDecorator):
    """Transparently Fernet-encrypts the column; the plaintext only ever exists in memory."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return security.encrypt(value) if value is not None else None

    def process_result_value(self, value, dialect):
        return security.decrypt(value) if value is not None else None
