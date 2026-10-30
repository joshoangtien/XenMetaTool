from datetime import datetime

from sqlmodel import Field, SQLModel

from app.db import EncryptedStr, UTCDateTime, utcnow

PLATFORMS = ("chatgpt", "cursor", "grok", "kiro", "gemini", "deepseek")


class Account(SQLModel, table=True):
    id: str = Field(primary_key=True)
    platform: str = Field(index=True)  # one of PLATFORMS
    email: str = Field(max_length=320)
    password: str | None = Field(default=None, sa_type=EncryptedStr)  # encrypted at rest; None → OAuth
    plan: str = "free"  # free | premium | api_key
    state: str = "in_use"  # in_use | locked
    usage: int = 0  # 0-100 (% of quota used)
    lifecycle: str = "active"  # active | creating | paying | paid
    used_since: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime, index=True)
    synced_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
