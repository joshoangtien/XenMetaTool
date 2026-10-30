import asyncio
import contextlib

from app.core.config import get_settings
from app.core.module import Module
from app.modules.mail import models  # noqa: F401 — register tables
from app.modules.mail.router import public, router
from app.modules.mail.service import poller_loop

_task: asyncio.Task | None = None


async def _startup() -> None:
    global _task
    if get_settings().mail_poller:
        _task = asyncio.create_task(poller_loop())


async def _shutdown() -> None:
    if _task:
        _task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _task


module = Module(
    name="mail",
    router=router,
    public_router=public,
    permissions={"mail.use": "Create temp mailboxes, read and share them"},
    event_permissions={"mail.": "mail.use"},
    on_startup=_startup,
    on_shutdown=_shutdown,
)
