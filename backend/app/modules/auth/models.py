from datetime import datetime

from sqlmodel import Field, SQLModel

from app.db import UTCDateTime, utcnow


class User(SQLModel, table=True):
    id: str = Field(primary_key=True)
    email: str = Field(max_length=320, unique=True, index=True)  # stored lower-cased
    name: str = Field(default="", max_length=120)
    password_hash: str = Field(max_length=255)
    is_active: bool = True
    email_verified_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    # account tier, upgraded with license keys (see app/core/plans.py)
    plan: str = Field(default="free", max_length=32)
    plan_expires_at: datetime | None = Field(default=None, sa_type=UTCDateTime)  # None = never
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    last_login_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    password_changed_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class Role(SQLModel, table=True):
    id: str = Field(primary_key=True)
    name: str = Field(max_length=64, unique=True, index=True)
    description: str = Field(default="", max_length=255)
    is_system: bool = False  # seeded; cannot be deleted (admin also cannot be edited)
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class RolePermission(SQLModel, table=True):
    __tablename__ = "role_permission"

    role_id: str = Field(foreign_key="role.id", primary_key=True, ondelete="CASCADE")
    permission: str = Field(primary_key=True, max_length=100)  # code or wildcard grant


class UserRole(SQLModel, table=True):
    __tablename__ = "user_role"

    user_id: str = Field(foreign_key="user.id", primary_key=True, ondelete="CASCADE")
    role_id: str = Field(foreign_key="role.id", primary_key=True, index=True, ondelete="CASCADE")


class AuthSession(SQLModel, table=True):
    """One login. Tokens are random and only their SHA-256 is stored."""

    __tablename__ = "auth_session"

    id: str = Field(primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    access_hash: str = Field(max_length=64, unique=True, index=True)
    access_expires_at: datetime = Field(sa_type=UTCDateTime)
    refresh_hash: str = Field(max_length=64, unique=True, index=True)
    # previous refresh token: presenting it again means it was stolen → the session is revoked
    prev_refresh_hash: str | None = Field(default=None, max_length=64, index=True)
    rotated_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    refresh_expires_at: datetime = Field(sa_type=UTCDateTime)
    remember: bool = False
    user_agent: str = Field(default="", max_length=255)
    ip: str = Field(default="", max_length=64)
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    last_used_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    revoked_at: datetime | None = Field(default=None, sa_type=UTCDateTime)


class AuthToken(SQLModel, table=True):
    """Single-use e-mailed token (password reset, e-mail verification)."""

    __tablename__ = "auth_token"

    id: str = Field(primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    purpose: str = Field(max_length=16)  # reset | verify
    token_hash: str = Field(max_length=64, unique=True, index=True)
    expires_at: datetime = Field(sa_type=UTCDateTime)
    used_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
