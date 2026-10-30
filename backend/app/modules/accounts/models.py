from datetime import datetime

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from app.db import EncryptedStr, UTCDateTime, utcnow


class Account(SQLModel, table=True):
    id: str = Field(primary_key=True)
    platform: str = Field(index=True)  # a key of platforms.PLATFORMS
    email: str = Field(max_length=320)
    plan: str = "free"  # free | premium | api_key
    state: str = "in_use"  # in_use | locked
    usage: int = 0  # 0-100 (% of quota used)
    lifecycle: str = "active"  # active | creating | paying | paid
    used_since: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime, index=True)
    synced_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    # filled in by platform actions
    validity: str = Field(default="unknown", index=True)  # unknown | valid | invalid
    expires_at: datetime | None = Field(default=None, sa_type=UTCDateTime)  # trial / subscription end
    checked_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    check_error: str | None = Field(default=None, max_length=500)


class AccountCredential(SQLModel, table=True):
    """One secret of an account: a password or a token. Listing `kind` alone never decrypts anything."""

    __tablename__ = "account_credential"
    __table_args__ = (UniqueConstraint("account_id", "kind"),)

    id: int | None = Field(default=None, primary_key=True)
    account_id: str = Field(foreign_key="account.id", index=True, ondelete="CASCADE")
    kind: str = Field(max_length=32)  # platforms.CREDENTIAL_KINDS
    value: str = Field(sa_type=EncryptedStr)
    updated_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
