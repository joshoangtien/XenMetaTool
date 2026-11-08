import asyncio
import contextlib

from app.core.module import Module
from app.modules.workflows import models  # noqa: F401 — register tables
from app.modules.workflows.engine import JOBS
from app.modules.workflows.router import public, router
from app.modules.workflows.service import scheduler_loop

_task: asyncio.Task | None = None


async def _startup() -> None:
    global _task
    _task = asyncio.create_task(scheduler_loop())


async def _shutdown() -> None:
    if _task:
        _task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _task


module = Module(
    name="workflows",
    router=router,
    public_router=public,
    jobs=JOBS,
    # auto: calls into private networks are allowed except in production; 1 / 0 to force
    settings={"workflows.http_private": "auto"},
    permissions={
        "workflows.read": "View workflows and their runs",
        "workflows.write": "Create, edit, enable and delete workflows",
        "workflows.run": "Run workflows by hand",
    },
    event_permissions={"workflows.": "workflows.read"},
    on_startup=_startup,
    on_shutdown=_shutdown,
)
