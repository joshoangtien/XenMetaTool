from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.db import utcnow
from app.modules.accounts import totp
from app.modules.accounts.models import Account, AccountCategory, AccountType
from app.modules.accounts.platforms import (
    ACCOUNT_TYPES,
    CREDENTIAL_KINDS,
    PLATFORMS,
    CredentialKind,
    PlatformPlugin,
    Validity,
)

MAX_IMPORT_CHARS = 20_000_000
MAX_NOTE = 2000
MAX_TAGS = 30
LINE_COLUMNS = ("email", *CREDENTIAL_KINDS, "plan", "category", "tags", "note", "ignore")
Key = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_-]{1,40}$")]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Secret = Annotated[str, StringConstraints(min_length=1, max_length=16_384)]  # session cookies can be long


def _clean_tags(value: Any) -> Any:
    """A list, or `a; b` from a CSV cell. Trimmed, without blanks or repeats, in the order given."""
    if isinstance(value, str):
        value = value.split(";")
    if not isinstance(value, list):
        return value
    cleaned = (str(t).strip() for t in value)
    return list(dict.fromkeys(t for t in cleaned if t))


Tag = Annotated[str, StringConstraints(max_length=50)]
Tags = Annotated[list[Tag], BeforeValidator(_clean_tags), Field(max_length=MAX_TAGS)]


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
    status_reason: str | None
    expires_at: datetime | None
    checked_at: datetime | None
    last_alive_at: datetime | None
    check_error: str | None
    tags: list[str]
    note: str
    category_id: str | None

    @classmethod
    def of(cls, a: Account, kinds: list[str]) -> "AccountOut":
        return cls(**a.model_dump(), has_password="password" in kinds, credentials=kinds)


class AccountIn(BaseModel):
    platform: str
    email: EmailStr
    credentials: dict[CredentialKind, Secret] = Field(default_factory=dict)
    plan: str = "free"
    tags: Tags = Field(default_factory=list)
    note: str = Field(default="", max_length=MAX_NOTE)
    category_id: str | None = None

    @model_validator(mode="after")
    def _known_to_platform(self) -> "AccountIn":
        plugin = PLATFORMS.get(self.platform)
        if plugin is None:
            raise ValueError(f"Unknown platform {self.platform!r}")
        if self.plan not in ACCOUNT_TYPES:
            raise ValueError(f"Unknown account type {self.plan!r}")
        unsupported = set(self.credentials) - set(plugin.credentials)
        if unsupported:
            raise ValueError(f"{plugin.label} does not use: {', '.join(sorted(unsupported))}")
        if "totp_secret" in self.credentials:
            self.credentials["totp_secret"] = totp.normalize(self.credentials["totp_secret"])
        return self


class AccountPatch(BaseModel):
    """Set by hand. Fields left out are kept."""

    validity: Validity | None = None
    status_reason: str | None = Field(default=None, max_length=500)
    tags: Tags | None = None
    note: str | None = Field(default=None, max_length=MAX_NOTE)
    category_id: str | None = None  # null clears it, leaving it out keeps it


class BulkUpdateIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=10_000)
    validity: Validity | None = None
    status_reason: str | None = Field(default=None, max_length=500)
    add_tags: Tags = Field(default_factory=list)
    remove_tags: Tags = Field(default_factory=list)
    category_id: str | None = None  # null clears it, leaving it out keeps it


class ImportRow(AccountIn):
    """One account in an import file. Everything but platform and email is optional."""

    model_config = ConfigDict(extra="ignore")

    state: Literal["in_use", "locked"] = "in_use"
    usage: int = Field(default=0, ge=0, le=100)
    lifecycle: Literal["active", "creating", "paying", "paid"] = "active"
    used_since: datetime = Field(default_factory=utcnow)
    synced_at: datetime | None = None
    validity: Validity = "unknown"
    status_reason: str | None = Field(default=None, max_length=500)
    expires_at: datetime | None = None
    checked_at: datetime | None = None
    last_alive_at: datetime | None = None
    check_error: str | None = Field(default=None, max_length=500)
    category: str | None = None  # by name: ids mean nothing in a file


Format = Literal["json", "csv", "lines"]  # lines: `email|pass|2FA|...`, one account per line, no header


class ExportIn(BaseModel):
    format: Format = "csv"
    ids: list[str] | None = Field(default=None, max_length=10_000)  # the selection; None → the platform, or everything
    platform: str | None = None
    include_secrets: bool = False


class ImportIn(BaseModel):
    format: Format
    content: str = Field(max_length=MAX_IMPORT_CHARS)
    on_duplicate: Literal["skip", "update"] = "skip"
    # for `lines`, which name nothing themselves: what each cell is, and the platform they're all on
    columns: list[str] = Field(default_factory=list, max_length=30)
    separator: str = Field(default="|", min_length=1, max_length=3)
    platform: str | None = None

    @model_validator(mode="after")
    def _lines_say_what_they_hold(self) -> "ImportIn":
        if self.format == "lines":
            if not self.platform or "email" not in self.columns:
                raise ValueError("Lines need a platform and an email column")
            unknown = set(self.columns) - set(LINE_COLUMNS)
            if unknown:
                raise ValueError(f"Unknown columns: {', '.join(sorted(unknown))}")
        return self


class ImportIssue(BaseModel):
    line: int
    message: str


class ImportPreview(BaseModel):
    total: int
    new: int
    duplicates: int
    invalid: int
    errors: list[ImportIssue]  # the first few; `invalid` has the full count
    ignored_columns: list[str]
    limit: int | None  # how many rows the plan allows at once; None = unlimited


class ImportResult(BaseModel):
    created: int
    updated: int
    skipped: int
    invalid: int


class PlatformDefIn(BaseModel):
    key: Key
    label: Label
    color: Color
    url: str = Field(default="", max_length=500)
    billing_url: str = Field(default="", max_length=500)
    credentials: list[CredentialKind] = Field(default_factory=list)
    position: int = Field(default=0, ge=0, le=100_000)

    @field_validator("url", "billing_url")
    @classmethod
    def _web_only(cls, value: str) -> str:
        # these get opened in a browser
        if value and not value.startswith(("https://", "http://")):
            raise ValueError("Must start with http:// or https://")
        return value


class TypeIn(BaseModel):
    key: Key
    label: Label
    color: Color
    position: int = Field(default=0, ge=0, le=100_000)


class CategoryIn(BaseModel):
    platform: Key
    name: Label
    position: int = Field(default=0, ge=0, le=100_000)


class CatalogOut(BaseModel):
    types: list[AccountType]
    categories: list[AccountCategory]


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


class BulkActionIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=10_000)
    language: str = Field(default="en", max_length=16)  # names the tasks


class BulkActionOut(BaseModel):
    tasks: list[dict]
    skipped: int  # selected accounts whose platform has no such action


class ActionResultOut(BaseModel):
    account: AccountOut
    message: str


class Ids(BaseModel):
    ids: list[str] = Field(max_length=10_000)
