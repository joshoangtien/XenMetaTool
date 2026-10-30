from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ValidationError
from sqlmodel import Session, col, func, select

from app.db import get_session
from app.modules.tasks.models import ACTIVE, Task
from app.modules.tasks.runner import runner
from app.services.events import get_bus

router = APIRouter(prefix="/tasks", tags=["tasks"])


class TaskCreate(BaseModel):
    job: str = Field(default="demo", max_length=100)
    name: str = Field(default="Task", min_length=1, max_length=200)
    params: dict = Field(default_factory=dict)


@router.get("/jobs")
def list_jobs() -> list[str]:
    return sorted(runner.jobs)


@router.get("")
def list_tasks(limit: int = Query(200, ge=1, le=1000), s: Session = Depends(get_session)) -> list[Task]:
    return list(s.exec(select(Task).order_by(col(Task.created_at).desc()).limit(limit)).all())


@router.get("/stats")
def stats(s: Session = Depends(get_session)) -> dict[str, int]:
    rows = dict(s.exec(select(Task.status, func.count()).group_by(Task.status)).all())
    return {
        "total": sum(rows.values()),
        **{k: rows.get(k, 0) for k in ("pending", "running", "done", "failed", "stopped")},
    }


@router.post("")
async def create_task(body: TaskCreate) -> Task:  # async: the runner needs the running event loop
    try:
        return runner.submit(body.job, body.name, body.params)
    except KeyError:
        raise HTTPException(400, f"Unknown job {body.job!r}") from None
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False)) from None


@router.post("/{task_id}/stop")
def stop_task(task_id: str, s: Session = Depends(get_session)) -> dict[str, bool]:
    task = s.get(Task, task_id)
    if task is None or task.status not in ACTIVE:
        raise HTTPException(404, "Task is not running")
    if not runner.stop(task_id):
        get_bus().publish("task.stop", {"id": task_id})  # running on another instance
    return {"ok": True}


@router.get("/{task_id}/logs")
def task_logs(task_id: str, after: int = Query(0, ge=0), s: Session = Depends(get_session)) -> list[dict]:
    """Log history; live lines arrive on the event stream as `task.log`."""
    if s.get(Task, task_id) is None:
        raise HTTPException(404, "Task not found")
    return runner.history(task_id, after)
