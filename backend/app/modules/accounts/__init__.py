from app.core.module import Module
from app.modules.accounts import catalog, models  # noqa: F401 — register tables
from app.modules.accounts.jobs import JOBS
from app.modules.accounts.router import router

module = Module(
    name="accounts",
    router=router,
    jobs=JOBS,
    permissions={
        "accounts.read": "View accounts",
        "accounts.write": "Add accounts, store their credentials and run platform actions",
        "accounts.delete": "Delete accounts",
        "accounts.reveal_password": "Copy stored account passwords and tokens",
        "accounts.export_secrets": "Export accounts with their passwords and tokens",
        "accounts.catalog": "Manage platforms, account types and categories",
    },
    event_permissions={"accounts.": "accounts.read"},
    on_startup=catalog.start,
    on_shutdown=catalog.stop,
)
