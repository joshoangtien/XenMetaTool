from app.core.module import Module
from app.modules.licenses import models  # noqa: F401 — register tables
from app.modules.licenses.router import router

module = Module(
    name="licenses",
    router=router,
    permissions={
        "licenses.read": "View license keys",
        "licenses.write": "Generate and revoke license keys",
    },
    event_permissions={"licenses.": "licenses.read"},
)
