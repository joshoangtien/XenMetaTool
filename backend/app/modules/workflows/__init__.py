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
    # http_private auto: private networks reachable on the user's own computer, not on a server; 1 / 0 to force.
    # browser_path: optional Chromium binary override; empty = CloakBrowser's stealth binary
    # cloakbrowser_key: cb_… license (free via cloakbrowser.dev); also accepts CLOAKBROWSER_LICENSE_KEY
    settings={
        "workflows.http_private": "auto",
        "workflows.browser_path": "",
        "workflows.cloakbrowser_key": "",
    },
    permissions={
        "workflows.read": "View workflows and their runs",
        "workflows.write": "Create, edit, enable and delete workflows",
        "workflows.run": "Run workflows by hand",
        "workflows.browser": "Use browser steps (open pages, click, type) in workflows",
    },
    event_permissions={"workflows.": "workflows.read"},
    on_startup=_startup,
    on_shutdown=_shutdown,
)
