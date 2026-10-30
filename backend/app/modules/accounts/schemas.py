from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints, model_validator

from app.modules.accounts.models import Account
from app.modules.accounts.platforms import PLATFORMS, CredentialKind, PlatformPlugin

Plan = Literal["free", "premium", "api_key"]
Secret = Annotated[str, StringConstraints(min_length=1, max_length=16_384)]  # session cookies can be long


class AccountOut(BaseModel):
    """Public view of an account — secrets are never listed, only which kinds exist."""

    id: str
    platform: str
    email: str
    has_password: bool
    credentials: list[str]
    plan: str
    state: str
    usage: int
    lifecycle: str
    used_since: datetime
    synced_at: datetime | None
    validity: str
    expires_at: datetime | None
    checked_at: datetime | None
    check_error: str | None

    @classmethod
    def of(cls, a: Account, kinds: list[str]) -> "AccountOut":
        return cls(**a.model_dump(), has_password="password" in kinds, credentials=kinds)


class AccountIn(BaseModel):
    platform: str
    email: EmailStr
    credentials: dict[CredentialKind, Secret] = Field(default_factory=dict)
    plan: Plan = "free"

    @model_validator(mode="after")
    def _known_to_platform(self) -> "AccountIn":
        plugin = PLATFORMS.get(self.platform)
        if plugin is None:
            raise ValueError(f"Unknown platform {self.platform!r}")
        unsupported = set(self.credentials) - set(plugin.credentials)
        if unsupported:
            raise ValueError(f"{plugin.label} does not use: {', '.join(sorted(unsupported))}")
        return self


class CredentialIn(BaseModel):
    value: Secret


class ActionOut(BaseModel):
    id: str
    labels: dict[str, str]


class PlatformOut(BaseModel):
    key: str
    label: str
    color: str
    url: str
    billing_url: str
    credentials: list[str]
    actions: list[ActionOut]

    @classmethod
    def of(cls, p: PlatformPlugin) -> "PlatformOut":
        return cls(
            key=p.key,
            label=p.label,
            color=p.color,
            url=p.url,
            billing_url=p.billing_url,
            credentials=list(p.credentials),
            actions=[ActionOut(id=a.id, labels=a.labels) for a in p.actions],
        )


class ActionResultOut(BaseModel):
    account: AccountOut
    message: str


class Ids(BaseModel):
    ids: list[str] = Field(max_length=10_000)
