from app.core.module import Module
from app.modules.accounts import models  # noqa: F401 — register tables
from app.modules.accounts.router import router

module = Module(name="accounts", router=router)
