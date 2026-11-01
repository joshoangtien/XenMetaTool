"""Platform plugins. Add one by creating a `PlatformPlugin` (or subclass) and listing it in `INSTALLED` —
tabs, the add-account form and row actions in the UI all come from this registry."""

from app.modules.accounts.platforms.base import (
    CREDENTIAL_KINDS,
    AccountView,
    Action,
    ActionResult,
    CredentialKind,
    PlatformError,
    PlatformPlugin,
    Validity,
)
from app.modules.accounts.platforms.catalog import INSTALLED

# The running copy of what admins configured; see accounts/catalog.py. Starts from the defaults so that code
# reading it before the database is up (scripts, imports) still works.
PLATFORMS: dict[str, PlatformPlugin] = {p.key: p for p in INSTALLED}
ACCOUNT_TYPES: set[str] = {"free", "premium", "api_key"}

__all__ = [
    "ACCOUNT_TYPES",
    "CREDENTIAL_KINDS",
    "PLATFORMS",
    "AccountView",
    "Action",
    "ActionResult",
    "CredentialKind",
    "PlatformError",
    "PlatformPlugin",
    "Validity",
]
