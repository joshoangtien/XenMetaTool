"""Task queue and in-process runner.

Jobs are async functions registered by modules (`Module.jobs`). `submit` only stores a pending row; a dispatcher
claims rows when there is room, so the queue survives a restart. The runner persists status/progress/log lines and
publishes them on the event bus (`task.created`, `task.updated`, `task.log`), so every UI — on any instance when
Redis is configured — updates in real time without polling.

A pending task starts when all of these hold:
  - `run_after` has passed (a retry waits here)
  - fewer than `concurrency` tasks run on this instance (the setting; follows changes live)
  - none of its `locks` is held: a key such as `account:<id>` belongs to one task at a time
  - its `task_group` has fewer than `group_concurrency` tasks running

Claiming is atomic, so instances never run the same task. Two instances could still claim tasks with the same lock
in the same instant; run one instance if that matters to your jobs.

A job may run more than once: after a restart (`resumable`) or a transient failure (`max_attempts`). It should keep
its progress with `ctx.state` / `ctx.save_state()` and skip what is already done.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import httpx
from pydantic import BaseModel
from sqlmodel import col, func, or_, select, update

from app.db import new_id, session_scope, utcnow
from app.modules.system.models import Setting
from app.modules.tasks.models import Task, TaskLog, task_view
from app.services.events import Subscription, get_bus, notify

log = logging.getLogger(__name__)

MAX_LINE = 4000
POLL_SECONDS = 2.0  # also picks up retries that came due and tasks submitted on another instance
MAX_CANDIDATES = 500


def classify(e: BaseException) -> tuple[str, bool]:
    """(category, transient) of a failure. An exception can say for itself with `category` / `transient` attributes."""
    if hasattr(e, "category"):
        return e.category, bool(getattr(e, "transient", False))
    if isinstance(e, TimeoutError | ConnectionError | httpx.TransportError):
        return "network", True
    return "internal", False


class JobContext:
    def __init__(self, runner: "TaskRunner", task: Task, params: Any) -> None:
        self._runner = runner
        self.task_id = task.id
        self.params = params
        self.attempt = task.attempt
        self.state: dict = dict(task.state or {})

    def log(self, line: str) -> int:
        """→ the line's sequence number."""
        return self._runner._log(self.task_id, line)

    def progress(self, value: int) -> None:
        self._runner._update(self.task_id, progress=max(0, min(100, int(value))))

    def save_state(self) -> None:
        """Checkpoint: a later run of this task starts with this `state`."""
        self._runner._update(self.task_id, state=dict(self.state))


@dataclass
class JobSpec:
    run: Callable[[JobContext], Awaitable[None]]
    params: type[BaseModel] | None = None
    # may run again from the start (or its checkpoint) after a restart; otherwise it fails as interrupted
    resumable: bool = False
    # runs in total when failures are transient; waits retry_delay, doubling each time
    max_attempts: int = 1
    retry_delay: float = 30.0
    # startable through POST /tasks; a job with its own permission checks sets this to False
    public: bool = True
    locks: Callable[[Any], Iterable[str]] | None = None
    group: Callable[[Any], str | None] | None = None


class TaskRunner:
    def __init__(self) -> None:
        self.jobs: dict[str, JobSpec] = {}
        self._handles: dict[str, asyncio.Task] = {}
        self._seq: dict[str, int] = {}
        self._held: set[str] = set()  # locks held outside a task, see try_hold
        self._limit = 2
        self._group_limit = 1
        self._closing = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake_event: asyncio.Event | None = None
        self._dispatcher: asyncio.Task | None = None
        self._control: Subscription | None = None
        self._control_task: asyncio.Task | None = None

    # ---- lifecycle ----

    def register(self, name: str, spec: JobSpec) -> None:
        if name in self.jobs:
            raise ValueError(f"Job {name!r} registered twice")
        self.jobs[name] = spec

    @property
    def started(self) -> bool:
        return self._dispatcher is not None

    async def start(self, recover: bool) -> None:
        self._closing = False
        self._loop = asyncio.get_running_loop()
        self._wake_event = asyncio.Event()
        self._read_limits()
        if recover:
            self._recover()
        self._control = get_bus().subscribe("task.stop", "settings.changed")
        self._control_task = asyncio.create_task(self._control_loop())
        self._dispatcher = asyncio.create_task(self._dispatch_loop())

    async def shutdown(self) -> None:
        self._closing = True  # a task cancelled from here on goes back to the queue instead of ending "stopped"
        if self._control:
            self._control.close()
        background = [t for t in (self._control_task, self._dispatcher) if t]
        handles = list(self._handles.values())
        for t in (*background, *handles):
            t.cancel()
        await asyncio.gather(*background, *handles, return_exceptions=True)
        self._dispatcher = self._control_task = None

    def _recover(self) -> None:
        """Tasks left running by a crash or restart: back to the queue if the job allows it, otherwise failed."""
        with session_scope() as s:
            interrupted = s.exec(select(Task).where(Task.status == "running")).all()
            for t in interrupted:
                self._interrupt(t)
                s.add(t)
            # a pending task whose job is gone (module disabled, job removed) could never start
            for t in s.exec(select(Task).where(Task.status == "pending", col(Task.job).not_in(self.jobs))).all():
                t.status, t.error, t.finished_at = "failed", "This job is no longer available", utcnow()
                s.add(t)
            s.commit()
            if interrupted:
                log.warning("recovered %d interrupted task(s)", len(interrupted))

    def _interrupt(self, t: Task) -> None:
        spec = self.jobs.get(t.job)
        if spec and spec.resumable:
            t.status, t.progress, t.attempt = (
                "pending",
                0,
                max(0, t.attempt - 1),
            )  # not the job's fault: no attempt used
        else:
            t.status, t.error, t.error_category = "failed", "Interrupted: backend restarted", "internal"
            t.finished_at = utcnow()

    def _setting(self, key: str, default: int) -> int:
        with session_scope() as s:
            row = s.get(Setting, key)
        try:
            return max(1, min(64, int(row.value))) if row else default
        except ValueError:
            return default

    def _read_limits(self) -> None:
        self._limit = self._setting("concurrency", 2)
        self._group_limit = self._setting("group_concurrency", 1)

    async def _control_loop(self) -> None:
        assert self._control  # noqa: S101
        async for event in self._control:
            if event.topic == "task.stop":
                self.stop((event.data or {}).get("id", ""))
            elif {"concurrency", "group_concurrency"} & set((event.data or {}).get("keys", [])):
                self._read_limits()
                self.wake()

    # ---- dispatching ----

    def wake(self) -> None:
        """Look at the queue now rather than at the next poll. Safe from any thread."""
        if self._loop and self._wake_event and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._wake_event.set)

    async def _dispatch_loop(self) -> None:
        assert self._wake_event  # noqa: S101
        while True:
            try:
                self._dispatch()
            except Exception:  # noqa: BLE001 — e.g. a busy database: the queue must keep going
                log.exception("task dispatch failed")
            try:
                await asyncio.wait_for(self._wake_event.wait(), POLL_SECONDS)
            except TimeoutError:
                pass
            self._wake_event.clear()

    def _dispatch(self) -> None:
        room = self._limit - len(self._handles)
        if room <= 0:
            return
        with session_scope() as s:
            held = set(self._held)
            groups: dict[str, int] = {}
            for locks, group in s.exec(select(Task.locks, Task.task_group).where(Task.status == "running")).all():
                held.update(locks or [])
                if group:
                    groups[group] = groups.get(group, 0) + 1
            candidates = s.exec(
                select(Task)
                .where(Task.status == "pending", or_(col(Task.run_after).is_(None), col(Task.run_after) <= utcnow()))
                .order_by(col(Task.created_at))
                .limit(MAX_CANDIDATES)
            ).all()

            for t in candidates:
                if room <= 0:
                    break
                spec = self.jobs.get(t.job)
                locks = set(t.locks or [])
                if spec is None or locks & held:
                    continue
                if t.task_group and groups.get(t.task_group, 0) >= self._group_limit:
                    continue
                claimed = s.exec(
                    update(Task).where(col(Task.id) == t.id, Task.status == "pending").values(status="running")
                ).rowcount
                s.commit()
                if not claimed:
                    continue  # another instance got there first
                held |= locks
                if t.task_group:
                    groups[t.task_group] = groups.get(t.task_group, 0) + 1
                room -= 1
                self._handles[t.id] = asyncio.create_task(self._run(t.id, spec))

    # ---- persistence + events ----

    def _update(self, task_id: str, **fields: Any) -> None:
        with session_scope() as s:
            t = s.get(Task, task_id)
            if t is None:
                return
            for k, v in fields.items():
                setattr(t, k, v)
            s.add(t)
            s.commit()
            s.refresh(t)
            data = task_view(t)
        get_bus().publish("task.updated", data)

    def _log(self, task_id: str, line: str) -> int:
        line = line[:MAX_LINE]
        with session_scope() as s:
            if task_id not in self._seq:  # continues the numbering after a retry or restart
                self._seq[task_id] = s.exec(select(func.max(TaskLog.seq)).where(TaskLog.task_id == task_id)).one() or 0
            seq = self._seq[task_id] = self._seq[task_id] + 1
            s.add(TaskLog(task_id=task_id, seq=seq, line=line))
            s.commit()
        get_bus().publish("task.log", {"task_id": task_id, "seq": seq, "line": line})
        return seq

    # ---- public API ----

    def submit(self, job: str, name: str, params: dict | None = None, created_by: str | None = None) -> Task:
        spec = self.jobs.get(job)
        if spec is None:
            raise KeyError(job)
        parsed = spec.params.model_validate(params or {}) if spec.params else (params or {})
        stored = parsed.model_dump(mode="json") if isinstance(parsed, BaseModel) else parsed
        task = Task(
            id=new_id(),
            name=name,
            job=job,
            params=stored,
            created_by=created_by,
            max_attempts=spec.max_attempts,
            locks=sorted(spec.locks(parsed)) if spec.locks else [],
            task_group=spec.group(parsed) if spec.group else None,
        )
        with session_scope() as s:
            s.add(task)
            s.commit()
            s.refresh(task)
            s.expunge(task)
        get_bus().publish("task.created", task_view(task))
        self.wake()
        return task

    async def _run(self, task_id: str, spec: JobSpec) -> None:
        try:
            with session_scope() as s:
                task = s.get(Task, task_id)
                task.attempt += 1
                s.add(task)
                s.commit()
                s.refresh(task)
                s.expunge(task)
                data = task_view(task)
            get_bus().publish("task.updated", data)
            params = spec.params.model_validate(task.params) if spec.params else task.params
            await spec.run(JobContext(self, task, params))
            self._update(task_id, status="done", progress=100, error=None, error_category=None, finished_at=utcnow())
            notify(
                task.name, "Task completed", level="success", code="task_done", task_id=task_id, user=task.created_by
            )
        except asyncio.CancelledError:
            if self._closing:
                self._log(task_id, "Backend stopping")
                with session_scope() as s:
                    t = s.get(Task, task_id)
                    self._interrupt(t)
                    s.add(t)
                    s.commit()
            else:
                self._log(task_id, "Task stopped")
                self._update(task_id, status="stopped", finished_at=utcnow())
        except Exception as e:  # noqa: BLE001 — a job failure must never take down the runner
            self._failed(task_id, spec, e)
        finally:
            self._handles.pop(task_id, None)
            self._seq.pop(task_id, None)
            self.wake()

    def _failed(self, task_id: str, spec: JobSpec, e: Exception) -> None:
        category, transient = classify(e)
        message = str(e)[:2000]
        log.warning("task %s failed (%s): %s", task_id, category, type(e).__name__)
        self._log(task_id, f"ERROR: {e}")
        with session_scope() as s:
            task = s.get(Task, task_id)
            attempt, max_attempts, name, created_by = task.attempt, task.max_attempts, task.name, task.created_by
        if transient and attempt < max_attempts:
            delay = spec.retry_delay * 2 ** (attempt - 1)
            self._log(task_id, f"Retrying in {delay:g}s (attempt {attempt + 1}/{max_attempts})")
            self._update(
                task_id,
                status="pending",
                error=message,
                error_category=category,
                run_after=utcnow() + timedelta(seconds=delay),
            )
            return
        self._update(task_id, status="failed", error=message, error_category=category, finished_at=utcnow())
        notify(name, message[:200], level="error", task_id=task_id, user=created_by)

    def stop(self, task_id: str) -> bool:
        handle = self._handles.get(task_id)
        if handle:
            handle.cancel()
        return handle is not None

    def cancel_pending(self, task_id: str) -> bool:
        """Stop a task that hasn't started (or is waiting to retry). False if it has been claimed meanwhile."""
        with session_scope() as s:
            done = s.exec(
                update(Task)
                .where(col(Task.id) == task_id, Task.status == "pending")
                .values(status="stopped", finished_at=utcnow())
            ).rowcount
            s.commit()
        if done:
            self._log(task_id, "Task stopped")
            self._update(task_id)  # publish
        return bool(done)

    def retry(self, task_id: str) -> bool:
        """Queue a finished task again; its checkpoint stays, so work already done isn't repeated."""
        with session_scope() as s:
            done = s.exec(
                update(Task)
                .where(col(Task.id) == task_id, col(Task.status).in_(("failed", "stopped")))
                .values(
                    status="pending",
                    attempt=0,
                    progress=0,
                    error=None,
                    error_category=None,
                    run_after=None,
                    finished_at=None,
                )
            ).rowcount
            s.commit()
        if done:
            self._log(task_id, "Retry requested")
            self._update(task_id)  # publish
            self.wake()
        return bool(done)

    def try_hold(self, key: str) -> bool:
        """Take a lock for work done outside a task, e.g. one action run directly. Pair with `release`.

        Tasks on this instance respect it; a task on another instance can't see it, only the reverse holds."""
        if key in self._held:
            return False
        with session_scope() as s:
            for locks in s.exec(select(Task.locks).where(Task.status == "running")).all():
                if key in (locks or []):
                    return False
        self._held.add(key)
        return True

    def release(self, key: str) -> None:
        self._held.discard(key)
        self.wake()

    def is_local(self, task_id: str) -> bool:
        return task_id in self._handles

    @staticmethod
    def history(task_id: str, after: int = 0, limit: int = 5000) -> list[dict]:
        with session_scope() as s:
            rows = s.exec(
                select(TaskLog)
                .where(TaskLog.task_id == task_id, TaskLog.seq > after)
                .order_by(col(TaskLog.seq))
                .limit(limit)
            ).all()
        return [{"seq": r.seq, "line": r.line} for r in rows]


runner = TaskRunner()
