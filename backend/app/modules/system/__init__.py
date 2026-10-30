from app.core.module import Module
from app.modules.system import models  # noqa: F401 — register tables
from app.modules.system.router import public, router

module = Module(
    name="system",
    router=router,
    public_router=public,
    settings={"proxy": "", "log_level": "INFO"},
)
