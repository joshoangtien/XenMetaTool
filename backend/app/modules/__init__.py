"""Installed feature modules, in startup order. Add a new module: create `app/modules/<name>/`,
expose `module = Module(...)` in its `__init__.py`, then list it here. Disable at runtime with
`XENMETA_DISABLED_MODULES=name1,name2` (system and auth can't be disabled)."""

import importlib

from app.core.module import Module

INSTALLED = ["system", "auth", "accounts", "tasks", "licenses", "mail", "workflows", "shop"]
CORE = {"system", "auth"}


def load_modules(disabled: list[str] | None = None) -> list[Module]:
    skip = set(disabled or []) - CORE
    return [importlib.import_module(f"app.modules.{name}").module for name in INSTALLED if name not in skip]


def import_all_models() -> None:
    """Alembic needs every table registered, including disabled modules'."""
    for name in INSTALLED:
        importlib.import_module(f"app.modules.{name}")
