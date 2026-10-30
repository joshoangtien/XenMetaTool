"""In-process task runner.

Jobs are async functions registered by modules (`Module.jobs`). The runner persists status/progress/log
lines and publishes them on the event bus (`task.created`, `task.updated`, `task.log`), so every UI —
on any instance when Redis is configured — updates in real time without polling.

Concurrency is bounded by the `concurrency` setting and follows changes live.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel
from sqlmodel import col, select, update

from app.db import new_id, session_scope, utcnow
from app.modules.system.models import Setting
from app.modules.tasks.models import ACTIVE, Task, TaskLog
from app.services.events import Subscription, get_bus, notify

log = logging.getLogger(__name__)

MAX_LINE = 4000


class JobContext:
    def __init__(self, runner: "TaskRunner", task: Task, params: Any) -> None:
        self._runner = runner
        self.task_id = task.id
        self.params = params

    def log(self, line: str) -> None:
        self._runner._log(self.task_id, line)

    def progress(self, value: int) -> None:
        self._runner._update(self.task_id, progress=max(0, min(100, int(value))))


@dataclass
class JobSpec:
    run: Callable[[JobContext], Awaitable[None]]
    params: type[BaseModel] | None = None


class _Limiter:
    """Semaphore whose size can change at runtime."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.active = 0
        self._cond = asyncio.Condition()

    async def acquire(self) -> None:
        async with self._cond:
            await self._cond.wait_for(lambda: self.active < self.limit)
            self.active += 1

    async def release(self) -> None:
        async with self._cond:
            self.active -= 1
            self._cond.notify_all()

    async def resize(self, limit: int) -> None:
        async with self._cond:
            self.limit = limit
            self._cond.notify_all()


def _task_dict(t: Task) -> dict:
    return t.model_dump(mode="json")


class TaskRunner:
    def __init__(self) -> None:
        self.jobs: dict[str, JobSpec] = {}
        self._handles: dict[str, asyncio.Task] = {}
        self._seq: dict[str, int] = {}
        self._limiter = _Limiter(2)
        self._control: Subscription | None = None
        self._control_task: asyncio.Task | None = None

    # ---- lifecycle ----

    def register(self, name: str, spec: JobSpec) -> None:
        if name in self.jobs:
            raise ValueError(f"Job {name!r} registered twice")
        self.jobs[name] = spec

    async def start(self, recover: bool) -> None:
        self._limiter = _Limiter(self._concurrency_setting())
        if recover:
            self._recover_stale()
        self._control = get_bus().subscribe("task.stop", "settings.changed")
        self._control_task = asyncio.create_task(self._control_loop())

    async def shutdown(self) -> None:
        if self._control:
            self._control.close()
        if self._control_task:
            self._control_task.cancel()
        handles = list(self._handles.values())
        for h in handles:
            h.cancel()
        await asyncio.gather(*handles, return_exceptions=True)

    def _recover_stale(self) -> None:
        """Tasks left active by a crash/restart can never finish — mark them failed."""
        with session_scope() as s:
            n = s.exec(
                update(Task)
                .where(col(Task.status).in_(ACTIVE))
                .values(status="failed", error="Interrupted: backend restarted", finished_at=utcnow())
            ).rowcount
            s.commit()
        if n:
            log.warning("marked %d interrupted task(s) as failed", n)

    def _concurrency_setting(self) -> int:
        with session_scope() as s:
            row = s.get(Setting, "concurrency")
        try:
            return max(1, min(64, int(row.value))) if row else 2
        except ValueError:
            return 2

    async def _control_loop(self) -> None:
        assert self._control  # noqa: S101
        async for event in self._control:
            if event.topic == "task.stop":
                self.stop((event.data or {}).get("id", ""))
            elif "concurrency" in (event.data or {}).get("keys", []):
                await self._limiter.resize(self._concurrency_setting())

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
            data = _task_dict(t)
        get_bus().publish("task.updated", data)

    def _log(self, task_id: str, line: str) -> None:
        line = line[:MAX_LINE]
        seq = self._seq.get(task_id, 0) + 1
        self._seq[task_id] = seq
        with session_scope() as s:
            s.add(TaskLog(task_id=task_id, seq=seq, line=line))
            s.commit()
        get_bus().publish("task.log", {"task_id": task_id, "seq": seq, "line": line})

    # ---- public API ----

    def submit(self, job: str, name: str, params: dict | None = None, created_by: str | None = None) -> Task:
        spec = self.jobs.get(job)
        if spec is None:
            raise KeyError(job)
        parsed = spec.params.model_validate(params or {}) if spec.params else (params or {})
        stored = parsed.model_dump(mode="json") if isinstance(parsed, BaseModel) else parsed
        task = Task(id=new_id(), name=name, job=job, params=stored, created_by=created_by)
        with session_scope() as s:
            s.add(task)
            s.commit()
            s.refresh(task)
        get_bus().publish("task.created", _task_dict(task))
        self._handles[task.id] = asyncio.create_task(self._run(task, spec, parsed))
        return task

    async def _run(self, task: Task, spec: JobSpec, params: Any) -> None:
        acquired = False
        try:
            await self._limiter.acquire()
            acquired = True
            self._update(task.id, status="running")
            await spec.run(JobContext(self, task, params))
            self._update(task.id, status="done", progress=100, finished_at=utcnow())
            notify(
                task.name, "Task completed", level="success", code="task_done", task_id=task.id, user=task.created_by
            )
        except asyncio.CancelledError:
            self._log(task.id, "Task stopped")
            self._update(task.id, status="stopped", finished_at=utcnow())
        except Exception as e:  # noqa: BLE001 — a job failure must never take down the runner
            log.exception("task %s failed", task.id)
            self._log(task.id, f"ERROR: {e}")
            self._update(task.id, status="failed", error=str(e)[:2000], finished_at=utcnow())
            notify(task.name, str(e)[:200], level="error", task_id=task.id, user=task.created_by)
        finally:
            if acquired:
                await self._limiter.release()
            self._handles.pop(task.id, None)
            self._seq.pop(task.id, None)

    def stop(self, task_id: str) -> bool:
        handle = self._handles.get(task_id)
        if handle:
            handle.cancel()
        return handle is not None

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
