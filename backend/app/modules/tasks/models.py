from datetime import datetime

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from app.db import UTCDateTime, utcnow

ACTIVE = ("pending", "running")


class Task(SQLModel, table=True):
    id: str = Field(primary_key=True)
    name: str = Field(max_length=200)
    job: str = Field(default="demo", max_length=100, index=True)
    params: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    status: str = Field(default="pending", index=True)  # pending | running | done | failed | stopped
    progress: int = 0
    error: str | None = Field(default=None, max_length=2000)
    error_category: str | None = Field(default=None, max_length=32)  # network | auth | rate_limit | platform | internal
    created_by: str | None = Field(default=None, max_length=32, index=True)  # user id (or "service")
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime, index=True)
    finished_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    # queue: a pending task runs once `run_after` has passed, its locks are free and its group has room
    attempt: int = 0  # runs so far, including the current one
    max_attempts: int = 1
    run_after: datetime | None = Field(default=None, sa_type=UTCDateTime)
    locks: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    task_group: str | None = Field(default=None, max_length=100)
    state: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))  # checkpoint, survives restarts


class TaskLog(SQLModel, table=True):
    __tablename__ = "task_log"

    id: int | None = Field(default=None, primary_key=True)
    task_id: str = Field(foreign_key="task.id", index=True, ondelete="CASCADE")
    seq: int
    line: str
    ts: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


def task_view(t: Task) -> dict:
    """What the API and events carry. Params, locks and state can list thousands of ids: too heavy for every tick."""
    return t.model_dump(mode="json", exclude={"params", "locks", "state"})
