import asyncio

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlmodel import Session, select

from app import __version__
from app.db import Setting, Task, get_session
from app.runner import runner

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    return {"status": "ok", "version": __version__}


# ---- tasks ----

class TaskCreate(BaseModel):
    name: str = "Task"
    steps: int = 10


@router.get("/tasks")
def list_tasks(s: Session = Depends(get_session)):
    return s.exec(select(Task).order_by(Task.created_at.desc())).all()


@router.post("/tasks")
async def create_task(body: TaskCreate):  # async: runner needs the running event loop
    # Placeholder job — replace with real work modules later.
    async def demo(task: Task, log):
        for i in range(1, body.steps + 1):
            log(f"[{task.id}] step {i}/{body.steps}")
            runner.set_progress(task.id, int(i * 100 / body.steps))
            await asyncio.sleep(0.5)
        log("Completed")

    return runner.submit(body.name, demo)


@router.post("/tasks/{task_id}/stop")
def stop_task(task_id: str):
    if not runner.stop(task_id):
        raise HTTPException(404, "Task is not running")
    return {"ok": True}


@router.get("/tasks/{task_id}/logs")
async def task_logs(task_id: str):
    history, q = runner.subscribe(task_id)
    running = runner.is_running(task_id)

    async def stream():
        try:
            for line in history:
                yield f"data: {line}\n\n"
            if running:
                while (line := await q.get()) is not None:
                    yield f"data: {line}\n\n"
            yield "event: end\ndata: \n\n"
        finally:
            runner.unsubscribe(task_id, q)

    return StreamingResponse(stream(), media_type="text/event-stream")


# ---- settings ----

@router.get("/settings")
def get_settings(s: Session = Depends(get_session)):
    return {row.key: row.value for row in s.exec(select(Setting)).all()}


@router.put("/settings")
def put_settings(body: dict[str, str], s: Session = Depends(get_session)):
    for k, v in body.items():
        row = s.get(Setting, k) or Setting(key=k)
        row.value = v
        s.add(row)
    s.commit()
    return {"ok": True}
