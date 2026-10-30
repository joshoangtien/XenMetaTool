import os
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import DateTime, TypeDecorator
from sqlmodel import Field, Session, SQLModel, create_engine

DATA_DIR = Path(os.environ.get("XENMETA_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

engine = create_engine(f"sqlite:///{DATA_DIR / 'xenmeta.db'}", connect_args={"check_same_thread": False})


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """SQLite drops tzinfo; re-attach UTC on read so the API always emits UTC (`...Z`)."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(timezone.utc).replace(tzinfo=None) if value and value.tzinfo else value

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=timezone.utc) if value else value


class Task(SQLModel, table=True):
    id: str = Field(primary_key=True)
    name: str
    status: str = "pending"  # pending | running | done | failed | stopped
    progress: int = 0
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


PLATFORMS = ("chatgpt", "cursor", "grok", "kiro", "gemini", "deepseek")


class Account(SQLModel, table=True):
    id: str = Field(primary_key=True)
    platform: str = Field(index=True)  # one of PLATFORMS
    email: str
    password: str | None = None  # None → signed in via OAuth
    plan: str = "free"  # free | premium | api_key
    state: str = "in_use"  # in_use | locked
    usage: int = 0  # 0-100 (% of quota used)
    lifecycle: str = "active"  # active | creating | paying | paid
    used_since: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    synced_at: datetime | None = Field(default=None, sa_type=UTCDateTime)


class Setting(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: str = ""


DEFAULT_SETTINGS = {
    "concurrency": "2",
    "proxy": "",
    "log_level": "INFO",
}


def init_db() -> None:
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        for k, v in DEFAULT_SETTINGS.items():
            if s.get(Setting, k) is None:
                s.add(Setting(key=k, value=v))
        s.commit()


def get_session():
    with Session(engine) as s:
        yield s
