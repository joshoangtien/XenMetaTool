from datetime import datetime

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from app.db import UTCDateTime, utcnow


class Workflow(SQLModel, table=True):
    """A graph of nodes (trigger → actions) drawn in the editor. `nodes` / `edges` keep the editor's shape:

    node: {"id": "http_1", "type": "http.request", "name": "...", "params": {...}, "position": {"x": 0, "y": 0}}
    edge: {"id": "e1", "source": "trigger_1", "target": "http_1", "sourceHandle": "main"}
    """

    id: str = Field(primary_key=True)
    name: str = Field(max_length=200)
    description: str = Field(default="", max_length=2000)
    nodes: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    edges: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    enabled: bool = False  # schedule and webhook triggers only fire while enabled; a manual run always works
    trigger: str = Field(default="trigger.manual", max_length=40)  # type of the trigger node, kept for listing
    schedule_minutes: int | None = None  # trigger.schedule
    next_run_at: datetime | None = Field(default=None, sa_type=UTCDateTime, index=True)
    webhook_key: str | None = Field(default=None, max_length=64, unique=True)  # trigger.webhook
    last_run_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    last_status: str | None = Field(default=None, max_length=16)
    created_by: str | None = Field(default=None, max_length=32, index=True)
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime, index=True)
    updated_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class WorkflowRun(SQLModel, table=True):
    """One execution. The task row (same id) has status, progress and logs; this links it to its workflow."""

    __tablename__ = "workflow_run"

    id: str = Field(primary_key=True)  # = task.id
    workflow_id: str = Field(foreign_key="workflow.id", index=True, ondelete="CASCADE")
    trigger: str = Field(default="manual", max_length=16)  # manual | schedule | webhook
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime, index=True)


class WorkflowRecord(SQLModel, table=True):
    """A row a `data.save` step stored: what a run entered or collected, kept after the run."""

    __tablename__ = "workflow_record"

    id: int | None = Field(default=None, primary_key=True)
    workflow_id: str = Field(foreign_key="workflow.id", index=True, ondelete="CASCADE")
    run_id: str | None = Field(default=None, max_length=32)
    data: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime, index=True)
