from app.core.module import Module
from app.modules.accounts import models  # noqa: F401 — register tables
from app.modules.accounts.router import router

module = Module(
    name="accounts",
    router=router,
    permissions={
        "accounts.read": "View accounts",
        "accounts.write": "Add, sync and sign out accounts",
        "accounts.delete": "Delete accounts",
        "accounts.reveal_password": "Copy stored account passwords",
    },
    event_permissions={"accounts.": "accounts.read"},
)
