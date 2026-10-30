"""In-process task runner: runs async jobs and fans their logs out to SSE subscribers."""

import asyncio
import uuid
from collections import defaultdict
from typing import Awaitable, Callable

from sqlmodel import Session

from app.db import Task, engine

Log = Callable[[str], None]
Job = Callable[[Task, Log], Awaitable[None]]


class TaskRunner:
    def __init__(self) -> None:
        self._handles: dict[str, asyncio.Task] = {}
        self._logs: dict[str, list[str]] = defaultdict(list)
        self._subscribers: dict[str, list[asyncio.Queue]] = defaultdict(list)

    def _update(self, task_id: str, **fields) -> None:
        with Session(engine) as s:
            t = s.get(Task, task_id)
            if t:
                for k, v in fields.items():
                    setattr(t, k, v)
                s.add(t)
                s.commit()

    def log(self, task_id: str, line: str) -> None:
        self._logs[task_id].append(line)
        for q in self._subscribers[task_id]:
            q.put_nowait(line)

    def _finish(self, task_id: str) -> None:
        for q in self._subscribers[task_id]:
            q.put_nowait(None)

    def submit(self, name: str, job: Job) -> Task:
        task = Task(id=uuid.uuid4().hex[:12], name=name)
        with Session(engine) as s:
            s.add(task)
            s.commit()
            s.refresh(task)

        async def wrapper():
            self._update(task.id, status="running")
            try:
                await job(task, lambda line: self.log(task.id, line))
                self._update(task.id, status="done", progress=100)
            except asyncio.CancelledError:
                self.log(task.id, "Task stopped")
                self._update(task.id, status="stopped")
            except Exception as e:  # noqa: BLE001
                self.log(task.id, f"ERROR: {e}")
                self._update(task.id, status="failed")
            finally:
                self._handles.pop(task.id, None)
                self._finish(task.id)

        self._handles[task.id] = asyncio.create_task(wrapper())
        return task

    def stop(self, task_id: str) -> bool:
        handle = self._handles.get(task_id)
        if handle:
            handle.cancel()
        return handle is not None

    def is_running(self, task_id: str) -> bool:
        return task_id in self._handles

    def set_progress(self, task_id: str, progress: int) -> None:
        self._update(task_id, progress=progress)

    def subscribe(self, task_id: str) -> tuple[list[str], asyncio.Queue]:
        q: asyncio.Queue = asyncio.Queue()
        self._subscribers[task_id].append(q)
        return list(self._logs[task_id]), q

    def unsubscribe(self, task_id: str, q: asyncio.Queue) -> None:
        self._subscribers[task_id].remove(q)


runner = TaskRunner()
