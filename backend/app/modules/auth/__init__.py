from app.core.module import Module
from app.db import session_scope
from app.modules.auth import models  # noqa: F401 — register tables
from app.modules.auth.router import public, router
from app.modules.auth.service import seed_roles


async def _startup() -> None:
    with session_scope() as s:
        seed_roles(s)


module = Module(
    name="auth",
    router=router,
    public_router=public,
    settings={"auth.registration": "open"},
    permissions={
        "users.read": "View users",
        "users.write": "Create, edit, disable users and reset their passwords",
        "roles.read": "View roles and permissions",
        "roles.write": "Create and edit roles",
    },
    event_permissions={"users.": "users.read", "roles.": "roles.read"},
    on_startup=_startup,
)
