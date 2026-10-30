from datetime import datetime

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from app.db import UTCDateTime, utcnow


class LicenseKey(SQLModel, table=True):
    __tablename__ = "license_key"

    id: str = Field(primary_key=True)
    key_hash: str = Field(max_length=64, unique=True, index=True)  # the key itself is shown once, never stored
    display: str = Field(max_length=24)  # XENM-AB12C-…
    plan: str = Field(max_length=32)
    duration_days: int | None = None  # None = lifetime
    max_uses: int = 1
    uses: int = 0
    expires_at: datetime | None = Field(default=None, sa_type=UTCDateTime)  # last day it can be redeemed
    revoked_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    note: str = Field(default="", max_length=255)
    created_by: str | None = Field(default=None, foreign_key="user.id", ondelete="SET NULL")
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class LicenseRedemption(SQLModel, table=True):
    __tablename__ = "license_redemption"
    __table_args__ = (UniqueConstraint("key_id", "user_id"),)  # one use per key per user, even under races

    id: str = Field(primary_key=True)
    key_id: str = Field(foreign_key="license_key.id", index=True, ondelete="CASCADE")
    user_id: str = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    plan: str = Field(max_length=32)
    previous_plan: str = Field(max_length=32)
    plan_expires_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    redeemed_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
