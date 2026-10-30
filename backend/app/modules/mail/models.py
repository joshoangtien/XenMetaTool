from datetime import datetime

from sqlalchemy import Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.db import EncryptedStr, UTCDateTime, utcnow


class Mailbox(SQLModel, table=True):
    id: str = Field(primary_key=True)
    owner_id: str = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    provider: str = Field(default="guerrilla", max_length=32)
    local_part: str = Field(max_length=64, index=True)
    domain: str = Field(max_length=64)
    address: str = Field(max_length=160)
    sid: str = Field(sa_type=EncryptedStr)  # provider session = read access to the inbox → encrypted
    note: str = Field(default="", max_length=500)
    # guest link: SHA-256 for lookup + the key encrypted so the owner can show the QR again
    share_hash: str | None = Field(default=None, max_length=64, unique=True, index=True)
    share_key: str | None = Field(default=None, sa_type=EncryptedStr)
    last_seq: int = 0  # highest provider message id seen
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    last_opened_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime, index=True)
    last_checked_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    # the poller checks a mailbox while someone is looking at it
    watched_until: datetime | None = Field(default=None, sa_type=UTCDateTime, index=True)


class MailMessage(SQLModel, table=True):
    __tablename__ = "mail_message"
    __table_args__ = (UniqueConstraint("mailbox_id", "provider_id"),)

    id: str = Field(primary_key=True)
    mailbox_id: str = Field(foreign_key="mailbox.id", index=True, ondelete="CASCADE")
    provider_id: str = Field(max_length=64)
    sender: str = Field(default="", max_length=320)
    subject: str = Field(default="", max_length=500)
    excerpt: str = Field(default="", max_length=500)
    body: str | None = Field(default=None, sa_type=Text)  # untrusted HTML — only ever rendered sandboxed
    received_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime, index=True)
    read: bool = False
    starred: bool = False
    is_verification: bool = False
    code: str | None = Field(default=None, max_length=16)
