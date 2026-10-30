from app.core.config import get_settings
from app.core.module import Module
from app.modules.tasks import models  # noqa: F401 — register tables
from app.modules.tasks.jobs import JOBS
from app.modules.tasks.router import router
from app.modules.tasks.runner import runner


async def _startup() -> None:
    await runner.start(recover=get_settings().task_recover_on_startup)


module = Module(
    name="tasks",
    router=router,
    jobs=JOBS,
    settings={"concurrency": "2", "group_concurrency": "1"},
    permissions={"tasks.read": "View tasks and logs", "tasks.run": "Start tasks", "tasks.stop": "Stop running tasks"},
    event_permissions={"task.": "tasks.read"},
    on_startup=_startup,
    on_shutdown=runner.shutdown,
)
