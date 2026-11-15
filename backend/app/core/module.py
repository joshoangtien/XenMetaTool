"""Feature-module contract.

A module is a package under `app/modules/<name>/` whose `__init__.py` exposes `module = Module(...)`:

    module = Module(
        name="accounts",
        router=router,                  # mounted under /api, auth applied automatically
        jobs={"accounts.sync": job},    # background jobs runnable through the task runner
        settings={"accounts.x": "1"},   # UI-editable settings with defaults
        permissions={"accounts.read": "View accounts"},  # checked with require_permission()
        event_permissions={"accounts.": "accounts.read"},  # who receives which realtime topics
        on_startup=..., on_shutdown=...,
    )

Models live in the module's `models.py` and must be imported by its `__init__.py` so Alembic sees them.
Register new modules in `app/modules/__init__.py::INSTALLED`.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from fastapi import APIRouter

if TYPE_CHECKING:
    from app.modules.tasks.runner import JobSpec

Hook = Callable[[], Awaitable[None]]


@dataclass
class Module:
    name: str
    router: APIRouter | None = None
    # public routes skip the bearer check (e.g. health). Use sparingly.
    public_router: APIRouter | None = None
    # mounted at the site root (no /api prefix, no auth): public pages such as the shop blog (/blog, /media)
    root_router: APIRouter | None = None
    jobs: dict[str, "JobSpec"] = field(default_factory=dict)
    # runtime settings editable from the UI, with defaults: {"concurrency": "2"}
    settings: dict[str, str] = field(default_factory=dict)
    # permission code → description; see app/core/permissions.py
    permissions: dict[str, str] = field(default_factory=dict)
    # realtime topic prefix → permission needed to receive it
    event_permissions: dict[str, str] = field(default_factory=dict)
    on_startup: Hook | None = None
    on_shutdown: Hook | None = None
