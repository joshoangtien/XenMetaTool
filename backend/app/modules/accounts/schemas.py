from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.modules.accounts.models import Account

Platform = Literal["chatgpt", "cursor", "grok", "kiro", "gemini", "deepseek"]
Plan = Literal["free", "premium", "api_key"]


class AccountOut(BaseModel):
    """Public view of an account — the password itself is never listed, only whether one exists."""

    id: str
    platform: str
    email: str
    has_password: bool
    plan: str
    state: str
    usage: int
    lifecycle: str
    used_since: datetime
    synced_at: datetime | None

    @classmethod
    def of(cls, a: Account) -> "AccountOut":
        return cls(**a.model_dump(exclude={"password"}), has_password=a.password is not None)


class AccountIn(BaseModel):
    platform: Platform
    email: EmailStr
    password: str | None = Field(default=None, min_length=1, max_length=512)
    plan: Plan = "free"


class Ids(BaseModel):
    ids: list[str] = Field(max_length=10_000)
