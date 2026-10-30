"""Contract between the accounts module and a platform plugin."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, get_args

CredentialKind = Literal[
    "password",
    "totp_secret",
    "recovery_email",
    "access_token",
    "refresh_token",
    "session_token",
    "api_key",
    "cookie",
]
# unknown: never determined · valid: works · expired: token ran out · invalid: refused · banned: locked by the platform
Validity = Literal["unknown", "valid", "expired", "invalid", "banned"]
CREDENTIAL_KINDS: tuple[str, ...] = get_args(CredentialKind)


class PlatformError(Exception):
    """A plugin failure whose message is safe to show the user and store. Never put a secret in it.

    `category` groups failures in statistics (network | auth | rate_limit | platform | internal). `transient` says
    trying again later may work, so a task retries it; an expired token, say, stays expired."""

    def __init__(self, message: str, category: str = "platform", transient: bool = False) -> None:
        super().__init__(message)
        self.category, self.transient = category, transient


@dataclass(frozen=True)
class Action:
    """Something a plugin can do to one account. `labels` is locale → text, so the UI needs no change for a new one."""

    id: str
    labels: dict[str, str]


CHECK = Action("check", {"vi": "Kiểm tra", "en": "Check", "zh": "检测"})
REFRESH_TOKEN = Action("refresh_token", {"vi": "Làm mới token", "en": "Refresh token", "zh": "刷新令牌"})
SYNC = Action("sync", {"vi": "Đồng bộ lại", "en": "Re-sync", "zh": "重新同步"})


@dataclass(frozen=True)
class AccountView:
    """What a plugin gets to see of an account: decrypted secrets, in memory, for this one call."""

    email: str
    credentials: dict[str, str]


@dataclass
class ActionResult:
    """Fields left as None stay as they are. `credentials` are upserted, e.g. a rotated refresh token."""

    validity: Validity | None = None
    plan: str | None = None
    usage: int | None = None
    expires_at: datetime | None = None
    credentials: dict[str, str] = field(default_factory=dict)
    message: str = ""


@dataclass(frozen=True)
class PlatformPlugin:
    """Declarative by default: an instance with no `actions` is a platform you can store accounts for.

    Subclass and implement `run_action` to add behaviour. Only use a platform's documented sign-in and API.
    """

    key: str
    label: str
    color: str  # hex, drawn as the platform's dot
    url: str = ""
    billing_url: str = ""
    credentials: tuple[CredentialKind, ...] = ("password",)  # what the add-account form asks for
    actions: tuple[Action, ...] = ()

    async def run_action(self, action_id: str, account: AccountView) -> ActionResult:
        raise NotImplementedError
