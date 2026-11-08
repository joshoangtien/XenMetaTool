"""Workflows: validation, storage, starting runs (by hand, on a schedule, from a webhook)."""

import asyncio
import logging
import secrets
import shutil
from datetime import timedelta
from typing import Any

from pydantic import BaseModel, Field, ValidationError
from sqlmodel import Session, col, select, update

from app.core.config import get_settings
from app.core.errors import AppError
from app.db import new_id, session_scope, utcnow
from app.modules.tasks.models import Task
from app.modules.tasks.runner import runner
from app.modules.workflows.engine import JOB, link_run
from app.modules.workflows.models import Workflow, WorkflowRun
from app.modules.workflows.nodes import NODE_TYPES
from app.modules.workflows.template import PLACEHOLDER
from app.services.events import get_bus

log = logging.getLogger(__name__)

MAX_NODES = 200
MAX_EDGES = 400
SCHEDULER_SECONDS = 20.0
ON_ERROR = ("stop", "continue", "branch")


class Position(BaseModel):
    x: float = 0
    y: float = 0


class NodeIn(BaseModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    type: str = Field(max_length=40)
    name: str = Field(default="", max_length=100)
    params: dict = Field(default_factory=dict)
    position: Position = Field(default_factory=Position)
    onError: str = "stop"  # noqa: N815 — the editor's name


class EdgeIn(BaseModel):
    id: str = Field(min_length=1, max_length=200)
    source: str = Field(max_length=64)
    target: str = Field(max_length=64)
    sourceHandle: str | None = Field(default="main", max_length=20)  # noqa: N815


class WorkflowIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    nodes: list[NodeIn] = Field(default_factory=list, max_length=MAX_NODES)
    edges: list[EdgeIn] = Field(default_factory=list, max_length=MAX_EDGES)
    enabled: bool = False


def _has_placeholder(value: Any) -> bool:
    if isinstance(value, str):
        return bool(PLACEHOLDER.search(value))
    if isinstance(value, dict):
        return any(_has_placeholder(v) for v in value.values())
    if isinstance(value, list):
        return any(_has_placeholder(v) for v in value)
    return False


def validate_graph(body: WorkflowIn, can: Any) -> NodeIn:
    """Raise AppError(422) on a graph that can't run. → the trigger node."""

    def bad(message: str) -> AppError:
        return AppError(422, message, "workflow_invalid")

    by_id: dict[str, NodeIn] = {}
    for n in body.nodes:
        if n.id in by_id:
            raise bad(f"Two nodes are called {n.id}")
        spec = NODE_TYPES.get(n.type)
        if spec is None:
            raise bad(f"Unknown node type {n.type}")
        if spec.permission and not can(spec.permission):
            raise bad(f"{n.name or n.id}: you need the {spec.permission} permission to use this node")
        if n.onError not in ON_ERROR:
            raise bad(f"{n.name or n.id}: unknown error mode {n.onError}")
        # parameters with placeholders are only known at run time; the rest are checked now
        if not _has_placeholder(n.params):
            try:
                spec.params.model_validate(n.params)
            except ValidationError as e:
                first = e.errors(include_url=False)[0]
                where = ".".join(str(x) for x in first["loc"]) or "params"
                raise bad(f"{n.name or n.id} → {where}: {first['msg']}") from None
        by_id[n.id] = n

    triggers = [n for n in body.nodes if NODE_TYPES[n.type].trigger]
    if len(triggers) != 1:
        raise bad("A workflow needs exactly one trigger")

    graph: dict[str, list[str]] = {n: [] for n in by_id}
    for e in body.edges:
        if e.source not in by_id or e.target not in by_id:
            raise bad("A connection points to a node that doesn't exist")
        handle = e.sourceHandle or "main"
        source = by_id[e.source]
        allowed = set(NODE_TYPES[source.type].outputs) | ({"error"} if source.onError == "branch" else set())
        if handle not in allowed:
            raise bad(f"{source.name or source.id} has no output {handle}")
        if NODE_TYPES[by_id[e.target].type].trigger:
            raise bad("Nothing can connect into a trigger")
        graph[e.source].append(e.target)

    # cycles would run forever; loops use flow.loop instead
    state: dict[str, int] = {}

    def visit(node: str) -> None:
        state[node] = 1
        for nxt in graph[node]:
            if state.get(nxt) == 1:
                raise bad("Connections form a cycle; use a Loop node to repeat steps")
            if nxt not in state:
                visit(nxt)
        state[node] = 2

    for node in graph:
        if node not in state:
            visit(node)
    return triggers[0]


def _apply(wf: Workflow, body: WorkflowIn, trigger: NodeIn) -> None:
    was_schedule = wf.schedule_minutes
    wf.name, wf.description, wf.enabled = body.name.strip(), body.description, body.enabled
    wf.nodes = [n.model_dump(mode="json") for n in body.nodes]
    wf.edges = [e.model_dump(mode="json") for e in body.edges]
    wf.trigger = trigger.type
    wf.schedule_minutes = int(trigger.params.get("minutes", 60)) if trigger.type == "trigger.schedule" else None
    if wf.trigger == "trigger.webhook":
        wf.webhook_key = wf.webhook_key or secrets.token_urlsafe(24)
    else:
        wf.webhook_key = None
    if wf.schedule_minutes and wf.enabled:
        if was_schedule != wf.schedule_minutes or wf.next_run_at is None:
            wf.next_run_at = utcnow() + timedelta(minutes=wf.schedule_minutes)
    else:
        wf.next_run_at = None
    wf.updated_at = utcnow()


def changed(workflow_id: str) -> None:
    get_bus().publish("workflows.changed", {"id": workflow_id})


def create(s: Session, body: WorkflowIn, can: Any, by: str | None) -> Workflow:
    trigger = validate_graph(body, can)
    wf = Workflow(id=new_id(), name=body.name, created_by=by)
    _apply(wf, body, trigger)
    s.add(wf)
    s.commit()
    s.refresh(wf)
    changed(wf.id)
    return wf


def save(s: Session, wf: Workflow, body: WorkflowIn, can: Any, by: str | None) -> Workflow:
    trigger = validate_graph(body, can)
    _apply(wf, body, trigger)
    wf.created_by = by or wf.created_by  # runs act for whoever saved it last (their notifications, mailboxes)
    s.add(wf)
    s.commit()
    s.refresh(wf)
    changed(wf.id)
    return wf


def set_enabled(s: Session, wf: Workflow, enabled: bool) -> Workflow:
    wf.enabled = enabled
    if enabled and wf.schedule_minutes:
        wf.next_run_at = utcnow() + timedelta(minutes=wf.schedule_minutes)
    elif not enabled:
        wf.next_run_at = None
    wf.updated_at = utcnow()
    s.add(wf)
    s.commit()
    s.refresh(wf)
    changed(wf.id)
    return wf


def delete(s: Session, wf: Workflow) -> None:
    run_ids = list(s.exec(select(WorkflowRun.id).where(WorkflowRun.workflow_id == wf.id)).all())
    s.delete(wf)
    s.commit()
    # screenshots of its runs and its browser profile (cookies) go with it
    root = get_settings().data_dir
    for run_id in run_ids:
        shutil.rmtree(root / "workflow-files" / run_id, ignore_errors=True)
    shutil.rmtree(root / "workflow-profiles" / wf.id, ignore_errors=True)
    changed(wf.id)


def start_run(wf: Workflow, data: Any, trigger: str, by: str | None, **repeat: Any) -> Task:
    if not wf.nodes:
        raise AppError(422, "The workflow is empty", "workflow_invalid")
    params = {"workflow_id": wf.id, "input": data, **{k: v for k, v in repeat.items() if v is not None}}
    task = runner.submit(JOB, f"⚡ {wf.name}"[:200], params, created_by=by)
    link_run(task.id, wf.id, trigger)
    get_bus().publish("workflows.run", {"workflow_id": wf.id, "run_id": task.id})
    return task


def runs(s: Session, workflow_id: str, limit: int = 50) -> list[tuple[WorkflowRun, Task]]:
    q = (
        select(WorkflowRun, Task)
        .join(Task, col(Task.id) == col(WorkflowRun.id))
        .where(WorkflowRun.workflow_id == workflow_id)
        .order_by(col(WorkflowRun.created_at).desc())
        .limit(limit)
    )
    return list(s.exec(q).all())


# ---- schedule ----


def fire_due() -> int:
    """Start every enabled scheduled workflow that is due. Claiming moves `next_run_at`, so instances don't double."""
    now = utcnow()
    started = 0
    with session_scope() as s:
        due = s.exec(
            select(Workflow).where(
                Workflow.enabled == True,  # noqa: E712
                col(Workflow.next_run_at).is_not(None),
                col(Workflow.next_run_at) <= now,
            )
        ).all()
        for wf in due:
            nxt = now + timedelta(minutes=wf.schedule_minutes or 60)
            claimed = s.exec(
                update(Workflow)
                .where(col(Workflow.id) == wf.id, col(Workflow.next_run_at) == wf.next_run_at)
                .values(next_run_at=nxt)
            ).rowcount
            s.commit()
            if not claimed:
                continue
            s.refresh(wf)
            try:
                start_run(wf, {"scheduled_at": now.isoformat()}, "schedule", wf.created_by)
                started += 1
            except AppError as e:
                log.warning("scheduled workflow %s not started: %s", wf.id, e.detail)
            changed(wf.id)
    return started


async def scheduler_loop() -> None:
    while True:
        try:
            fire_due()
        except Exception:  # noqa: BLE001 — e.g. a busy database: try again next round
            log.exception("workflow scheduler failed")
        await asyncio.sleep(SCHEDULER_SECONDS)


def by_webhook_key(s: Session, key: str) -> Workflow | None:
    if not key or len(key) > 64:
        return None
    wf = s.exec(select(Workflow).where(Workflow.webhook_key == key)).first()
    if wf is None or not secrets.compare_digest(wf.webhook_key or "", key):
        return None
    return wf
