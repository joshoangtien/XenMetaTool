from datetime import datetime

from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.db import EncryptedStr, UTCDateTime, utcnow


class Account(SQLModel, table=True):
    id: str = Field(primary_key=True)
    platform: str = Field(index=True)  # a key of platforms.PLATFORMS
    email: str = Field(max_length=320)
    plan: str = "free"  # a key of AccountType
    state: str = "in_use"  # in_use | locked
    usage: int = 0  # 0-100 (% of quota used)
    lifecycle: str = "active"  # active | creating | paying | paid
    used_since: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime, index=True)
    synced_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    # set by platform actions, or by hand after looking at the account
    validity: str = Field(default="unknown", index=True)  # platforms.Validity
    status_reason: str | None = Field(default=None, max_length=500)  # why it has that status
    expires_at: datetime | None = Field(default=None, sa_type=UTCDateTime)  # what the plugin reports: token or plan end
    checked_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    last_alive_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    check_error: str | None = Field(default=None, max_length=500)  # the last check failed; `validity` is unchanged
    # the owner's own bookkeeping: batch, source, who holds it…
    tags: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    note: str = Field(default="", max_length=2000)
    # no foreign key: see migration 0008. Cleared when the category is deleted.
    category_id: str | None = Field(default=None, index=True)


class PlatformDef(SQLModel, table=True):
    """A platform as admins configure it. A plugin with the same key adds behaviour (platforms/)."""

    __tablename__ = "platform_def"

    key: str = Field(primary_key=True, max_length=40)
    label: str = Field(max_length=60)
    color: str = Field(max_length=7)
    url: str = Field(default="", max_length=500)
    billing_url: str = Field(default="", max_length=500)
    credentials: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    position: int = 0


class AccountType(SQLModel, table=True):
    __tablename__ = "account_type"

    key: str = Field(primary_key=True, max_length=40)
    label: str = Field(max_length=60)
    color: str = Field(max_length=7)
    position: int = 0


class AccountCategory(SQLModel, table=True):
    """A subdivision of one platform, e.g. ChatGPT → Plus."""

    __tablename__ = "account_category"
    __table_args__ = (UniqueConstraint("platform", "name"),)

    id: str = Field(primary_key=True)
    platform: str = Field(index=True, max_length=40)
    name: str = Field(max_length=60)
    position: int = 0


class AccountCredential(SQLModel, table=True):
    """One secret of an account: a password or a token. Listing `kind` alone never decrypts anything."""

    __tablename__ = "account_credential"
    __table_args__ = (UniqueConstraint("account_id", "kind"),)

    id: int | None = Field(default=None, primary_key=True)
    account_id: str = Field(foreign_key="account.id", index=True, ondelete="CASCADE")
    kind: str = Field(max_length=32)  # platforms.CREDENTIAL_KINDS
    value: str = Field(sa_type=EncryptedStr)
    updated_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
