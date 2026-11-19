"""Node types a workflow can use. Each one validates its parameters (after placeholders are filled) and returns an
output that later nodes read as `{{ nodes.<id>.… }}`.

Add a type: write a params model and an async `run(ctx, params) -> NodeResult`, then list it in `NODE_TYPES`. The
editor's palette (frontend `modules/workflows/nodes.ts`) lists the same types with their labels and fields.
"""

import asyncio
import ipaddress
import json
import re
import secrets
import socket
import string
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.config import get_settings
from app.db import session_scope, utcnow
from app.modules.system.models import Setting
from app.modules.workflows.template import to_text
from app.services.events import get_bus, notify

MAX_BODY = 2 * 1024 * 1024
TRIGGERS = ("trigger.manual", "trigger.schedule", "trigger.webhook")


class NodeError(Exception):
    """A failure to show as is: the message is meant for the user."""

    category = "platform"

    def __init__(self, message: str, transient: bool = False) -> None:
        super().__init__(message)
        self.transient = transient


class StopRun(Exception):  # noqa: N818 — a signal, not an error
    """`flow.stop` in success mode: end the run here, as done."""


@dataclass
class NodeResult:
    output: Any = None
    branch: str = "main"  # which outgoing handle to follow


@dataclass
class NodeContext:
    node_id: str
    owner: str | None  # user who saved the workflow: notifications and mailboxes are theirs
    log: Callable[[str], None]
    run_id: str = ""
    workflow_id: str = ""
    browser: Callable[[], Any] = lambda: None  # the run's BrowserSession, created on first use


@dataclass
class NodeType:
    params: type[BaseModel]
    run: Callable[[NodeContext, Any], Awaitable[NodeResult]]
    outputs: tuple[str, ...] = ("main",)
    permission: str | None = None  # needed to save a workflow that uses it
    trigger: bool = False
    extra: dict = field(default_factory=dict)


class KeyValue(BaseModel):
    key: str = Field(default="", max_length=200)
    value: Any = ""


# ---- triggers: their output is the run's input ----


class NoParams(BaseModel):
    pass


class RepeatParams(BaseModel):
    """On every trigger: run the whole graph again, `repeat` times (0 = until stopped), pausing in between."""

    repeat: int = Field(default=1, ge=0, le=1_000_000)
    interval: float = Field(default=0, ge=0, le=86_400)
    continue_on_error: bool = False  # a failed pass doesn't end the repeats


class ScheduleParams(RepeatParams):
    minutes: int = Field(default=60, ge=1, le=60 * 24 * 7)


async def _trigger(ctx: NodeContext, p: Any) -> NodeResult:
    return NodeResult()  # the engine fills the output with the input


# ---- data ----


class LogParams(BaseModel):
    message: Any = ""


async def _log(ctx: NodeContext, p: LogParams) -> NodeResult:
    text = to_text(p.message)
    ctx.log(text[:2000])
    return NodeResult({"message": text})


class SetParams(BaseModel):
    fields: list[KeyValue] = Field(default_factory=list, max_length=100)


async def _set(ctx: NodeContext, p: SetParams) -> NodeResult:
    return NodeResult({f.key: f.value for f in p.fields if f.key})


# ---- random data: a fresh value on every pass (sign-ups, test data) ----

RANDOM_KINDS = (
    "text",
    "number",
    "email",
    "username",
    "name",
    "phone",
    "password",
    "uuid",
    "date",
    "pick",
)
FIRST = ("An", "Bình", "Chi", "Dũng", "Giang", "Hà", "Khánh", "Linh", "Minh", "Nam", "Phương", "Quân", "Thảo", "Vy")
LAST = ("Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Phan", "Vũ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý")


class RandomField(BaseModel):
    key: str = Field(min_length=1, max_length=100)
    kind: Literal[RANDOM_KINDS] = "text"  # type: ignore[valid-type]
    # text/username/password: length · number: "min-max" · email: domain · pick: choices, one per line or comma
    option: str = Field(default="", max_length=2000)

    @field_validator("option", mode="before")
    @classmethod
    def _text(cls, v: Any) -> str:
        return to_text(v)


class RandomParams(BaseModel):
    fields: list[RandomField] = Field(default_factory=list, max_length=50)


def random_value(kind: str, option: str) -> Any:
    rng = secrets.SystemRandom()
    alnum = string.ascii_lowercase + string.digits

    def length(default: int) -> int:
        try:
            return max(1, min(256, int(option)))
        except ValueError:
            return default

    if kind == "text":
        return "".join(rng.choice(alnum) for _ in range(length(8)))
    if kind == "username":
        return rng.choice(string.ascii_lowercase) + "".join(rng.choice(alnum) for _ in range(length(10) - 1))
    if kind == "password":
        n = max(8, length(14))
        pools = (string.ascii_lowercase, string.ascii_uppercase, string.digits, "!@#$%^&*")
        chars = [rng.choice(p) for p in pools] + [rng.choice("".join(pools)) for _ in range(n - len(pools))]
        rng.shuffle(chars)
        return "".join(chars)
    if kind == "number":
        lo, _, hi = option.partition("-")
        try:
            a, b = int(lo or 0), int(hi or 1000)
        except ValueError:
            raise NodeError(f"Number range {option!r}: use min-max, e.g. 1-100") from None
        return rng.randint(min(a, b), max(a, b))
    if kind == "email":
        domain = option.strip().lstrip("@") or "example.com"
        return f"{random_value('username', '10')}@{domain}"
    if kind == "name":
        return f"{rng.choice(LAST)} {rng.choice(FIRST)}"
    if kind == "phone":
        return "0" + rng.choice("35789") + "".join(rng.choice(string.digits) for _ in range(8))
    if kind == "uuid":
        return str(uuid.uuid4())
    if kind == "date":
        return (utcnow() - timedelta(days=rng.randint(18 * 365, 50 * 365))).date().isoformat()
    if kind == "pick":
        choices = [c.strip() for c in re.split(r"[\n,]", option) if c.strip()]
        if not choices:
            raise NodeError("Pick needs choices, one per line or separated by commas")
        return rng.choice(choices)
    raise NodeError(f"Unknown random kind {kind}")


async def _random(ctx: NodeContext, p: RandomParams) -> NodeResult:
    return NodeResult({f.key: random_value(f.kind, f.option) for f in p.fields})


# ---- saved data: rows kept with the workflow, viewable and exportable as CSV ----


class SaveParams(BaseModel):
    fields: list[KeyValue] = Field(default_factory=list, min_length=1, max_length=100)


async def _save(ctx: NodeContext, p: SaveParams) -> NodeResult:
    from app.modules.workflows.models import WorkflowRecord

    data = {f.key: f.value for f in p.fields if f.key}
    if len(json.dumps(data, default=str)) > 100_000:
        raise NodeError("A saved row is limited to 100 KB")
    with session_scope() as s:
        row = WorkflowRecord(workflow_id=ctx.workflow_id, run_id=ctx.run_id or None, data=data)
        s.add(row)
        s.commit()
        row_id = row.id
    get_bus().publish("workflows.records", {"workflow_id": ctx.workflow_id})
    ctx.log(f"Saved row #{row_id}")
    return NodeResult({"id": row_id, **data})


class NotifyParams(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    message: str = Field(default="", max_length=1000)
    level: Literal["info", "success", "warning", "error"] = "info"

    @field_validator("title", "message", mode="before")
    @classmethod
    def _text(cls, v: Any) -> str:
        return to_text(v)


async def _notify(ctx: NodeContext, p: NotifyParams) -> NodeResult:
    notify(p.title, p.message, level=p.level, user=ctx.owner)
    return NodeResult({"sent": True})


# ---- flow ----

Operator = Literal[
    "equals",
    "not_equals",
    "contains",
    "not_contains",
    "starts_with",
    "ends_with",
    "gt",
    "gte",
    "lt",
    "lte",
    "is_empty",
    "not_empty",
    "is_true",
    "is_false",
    "regex",
]


class IfParams(BaseModel):
    left: Any = None
    operator: Operator = "equals"
    right: Any = None


def _number(v: Any) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        raise NodeError(f"{v!r} is not a number") from None


def compare(left: Any, op: str, right: Any) -> bool:
    if op == "is_empty":
        return left in (None, "", [], {})
    if op == "not_empty":
        return left not in (None, "", [], {})
    if op in ("is_true", "is_false"):
        truthy = left is True or to_text(left).strip().lower() in ("true", "1", "yes")
        return truthy if op == "is_true" else not truthy
    if op in ("gt", "gte", "lt", "lte"):
        a, b = _number(left), _number(right)
        return {"gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}[op]
    if op in ("contains", "not_contains"):
        needle = to_text(right)
        found = any(to_text(x) == needle for x in left) if isinstance(left, list) else needle in to_text(left)
        return found if op == "contains" else not found
    a, b = to_text(left), to_text(right)
    if op == "equals":
        return a == b
    if op == "not_equals":
        return a != b
    if op == "starts_with":
        return a.startswith(b)
    if op == "ends_with":
        return a.endswith(b)
    if op == "regex":
        if len(b) > 500:
            raise NodeError("Pattern is too long")
        try:
            return re.search(b, a[:100_000]) is not None
        except re.error as e:
            raise NodeError(f"Invalid pattern: {e}") from None
    raise NodeError(f"Unknown operator {op}")


async def _if(ctx: NodeContext, p: IfParams) -> NodeResult:
    result = compare(p.left, p.operator, p.right)
    return NodeResult({"result": result}, "true" if result else "false")


class DelayParams(BaseModel):
    seconds: float = Field(default=1, ge=0, le=86_400)


async def _delay(ctx: NodeContext, p: DelayParams) -> NodeResult:
    await asyncio.sleep(p.seconds)
    return NodeResult({"waited": p.seconds})


class LoopParams(BaseModel):
    mode: Literal["items", "count"] = "items"
    items: Any = None
    count: int = Field(default=3, ge=1, le=10_000)  # mode "count": {{ item }} is 1…count

    @model_validator(mode="after")
    def _counted(self) -> "LoopParams":
        if self.mode == "count":
            self.items = list(range(1, self.count + 1))
        return self

    @field_validator("items", mode="before")
    @classmethod
    def _list(cls, v: Any) -> list:
        if v is None:
            return []
        if isinstance(v, str):
            text = v.strip()
            if text.startswith("["):
                try:
                    v = json.loads(text)
                except ValueError:
                    pass
            else:
                v = [line.strip() for line in text.splitlines() if line.strip()]
        if isinstance(v, dict):
            v = [{"key": k, "value": x} for k, x in v.items()]
        if not isinstance(v, list):
            raise ValueError("needs a list (a placeholder pointing to one, a JSON array, or one item per line)")
        if len(v) > 10_000:
            raise ValueError("at most 10000 items")
        return v


async def _loop(ctx: NodeContext, p: LoopParams) -> NodeResult:
    return NodeResult({"count": len(p.items), "items": p.items})  # the engine runs the "item" branch per item


class StopParams(BaseModel):
    mode: Literal["success", "error"] = "error"
    message: str = Field(default="", max_length=1000)

    @field_validator("message", mode="before")
    @classmethod
    def _text(cls, v: Any) -> str:
        return to_text(v)


async def _stop(ctx: NodeContext, p: StopParams) -> NodeResult:
    if p.mode == "success":
        if p.message:
            ctx.log(p.message)
        raise StopRun(p.message)
    raise NodeError(p.message or "Stopped by the workflow")


# ---- HTTP ----


class HttpParams(BaseModel):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"] = "GET"
    url: str = Field(min_length=1, max_length=4000)
    headers: list[KeyValue] = Field(default_factory=list, max_length=50)
    query: list[KeyValue] = Field(default_factory=list, max_length=50)
    body_type: Literal["none", "json", "text", "form"] = "none"
    body: Any = ""
    timeout: float = Field(default=30, ge=1, le=120)
    fail_on_status: bool = True

    @field_validator("url", mode="before")
    @classmethod
    def _url(cls, v: Any) -> str:
        url = str(v or "").strip()
        if urlsplit(url).scheme not in ("http", "https"):
            raise ValueError("must start with http:// or https://")
        return url


def on_users_machine() -> bool:
    """Local dev, or the desktop app (production, but only listening on loopback): the user's own computer."""
    settings = get_settings()
    return settings.env != "production" or settings.host in ("127.0.0.1", "localhost", "::1")


def private_network_allowed() -> bool:
    """Server installs can't call into their own network unless an admin allows it; desktop/local can."""
    with session_scope() as s:
        row = s.get(Setting, "workflows.http_private")
    value = (row.value if row else "auto").strip().lower()
    if value in ("1", "true", "yes"):
        return True
    if value in ("0", "false", "no"):
        return False
    return on_users_machine()


async def check_host(url: httpx.URL) -> None:
    host = url.host
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, url.port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise NodeError(f"Cannot resolve {host}", transient=True) from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise NodeError(
                f"{host} is a private address; an admin can allow it with the workflows.http_private setting"
            )


async def _http(ctx: NodeContext, p: HttpParams) -> NodeResult:
    hooks = {} if private_network_allowed() else {"request": [lambda r: check_host(r.url)]}
    kwargs: dict[str, Any] = {
        "headers": {h.key: to_text(h.value) for h in p.headers if h.key},
        "params": {q.key: to_text(q.value) for q in p.query if q.key},
    }
    if p.body_type == "json":
        body = p.body
        if isinstance(body, str):
            try:
                body = json.loads(body) if body.strip() else None
            except ValueError:
                raise NodeError("Body is not valid JSON") from None
        kwargs["json"] = body
    elif p.body_type == "text":
        kwargs["content"] = to_text(p.body)
    elif p.body_type == "form":
        body = p.body
        if isinstance(body, str):
            try:
                body = json.loads(body) if body.strip() else {}
            except ValueError:
                raise NodeError("Form body must be a JSON object of fields") from None
        if not isinstance(body, dict):
            raise NodeError("Form body must be a JSON object of fields")
        kwargs["data"] = {k: to_text(v) for k, v in body.items()}

    ctx.log(f"{p.method} {p.url}")
    async with (
        httpx.AsyncClient(timeout=p.timeout, follow_redirects=True, max_redirects=5, event_hooks=hooks) as client,
        client.stream(p.method, p.url, **kwargs) as r,
    ):
        chunks, size = [], 0
        async for chunk in r.aiter_bytes():
            size += len(chunk)
            if size > MAX_BODY:
                raise NodeError("Response is larger than 2 MB")
            chunks.append(chunk)
    raw = b"".join(chunks)
    text = raw.decode(r.encoding or "utf-8", errors="replace")
    body: Any = text
    if "json" in r.headers.get("content-type", "") or text[:1] in ("{", "["):
        try:
            body = json.loads(text)
        except ValueError:
            body = text
    output = {"status": r.status_code, "ok": r.is_success, "headers": dict(r.headers), "body": body}
    if p.fail_on_status and r.status_code >= 400:
        raise NodeError(f"HTTP {r.status_code}", transient=r.status_code in (429, 502, 503, 504))
    return NodeResult(output)


# ---- app integrations ----


class AccountsParams(BaseModel):
    platform: str = Field(min_length=1, max_length=40)
    action: str = Field(min_length=1, max_length=40)
    validity: str = Field(default="", max_length=20)  # "" = any
    tag: str = Field(default="", max_length=60)
    ids: Any = ""  # list, or ids separated by commas / lines; empty = every matching account
    limit: int = Field(default=50, ge=1, le=1000)

    @field_validator("ids", mode="before")
    @classmethod
    def _ids(cls, v: Any) -> list[str]:
        if v in (None, ""):
            return []
        if isinstance(v, str):
            v = re.split(r"[\s,;]+", v)
        if not isinstance(v, list):
            raise ValueError("needs a list of account ids")
        return [str(x).strip() for x in v if str(x).strip()][:1000]


async def _accounts(ctx: NodeContext, p: AccountsParams) -> NodeResult:
    try:
        from sqlmodel import col, select

        from app.modules.accounts import service
        from app.modules.accounts.jobs import account_lock
        from app.modules.accounts.models import Account
        from app.modules.accounts.platforms import PLATFORMS, PlatformError
        from app.modules.tasks.runner import runner
    except ImportError:  # pragma: no cover
        raise NodeError("The accounts module is not installed") from None

    plugin = PLATFORMS.get(p.platform)
    if plugin is None:
        raise NodeError(f"Unknown platform {p.platform}")
    if p.action not in {a.id for a in plugin.actions}:
        raise NodeError(f"{plugin.label} has no action {p.action}")

    with session_scope() as s:
        q = select(Account).where(Account.platform == p.platform)
        if p.validity:
            q = q.where(Account.validity == p.validity)
        if p.ids:
            q = q.where(col(Account.id).in_(p.ids))
        rows = [a for a in s.exec(q.order_by(col(Account.used_since))).all() if not p.tag or p.tag in (a.tags or [])]
        targets = [(a.id, a.email) for a in rows[: p.limit]]

    results, ok = [], 0
    for account_id, email in targets:
        key = account_lock(account_id)
        if not runner.try_hold(key):
            results.append({"id": account_id, "email": email, "ok": False, "message": "Busy in another task"})
            continue
        try:
            with session_scope() as s:
                a = s.get(Account, account_id)
                if a is None:
                    continue
                result = await service.run_action(s, a, p.action)
            ok += 1
            results.append({"id": account_id, "email": email, "ok": True, "message": result.message or "OK"})
            ctx.log(f"{email}: {result.message or 'OK'}")
        except PlatformError as e:
            results.append({"id": account_id, "email": email, "ok": False, "message": str(e)})
            ctx.log(f"ERROR: {email}: {e}")
        finally:
            runner.release(key)
    return NodeResult({"total": len(targets), "ok": ok, "failed": len(targets) - ok, "results": results})


class MailCreateParams(BaseModel):
    """Create a temp mailbox owned by the workflow saver: random, fully custom, or prefix+random."""

    mode: Literal["random", "custom", "prefix"] = "random"
    domain: str = Field(default="", max_length=64)
    local_part: str = Field(default="", max_length=63)  # custom mode
    prefix: str = Field(default="", max_length=40)  # prefix mode → `{prefix}{random}@{domain}`

    @field_validator("domain", "local_part", "prefix", mode="before")
    @classmethod
    def _text(cls, v: Any) -> str:
        return to_text(v).strip()

    @model_validator(mode="after")
    def _needed(self) -> "MailCreateParams":
        if self.mode == "custom" and not self.local_part:
            raise ValueError("custom mode needs local_part")
        if self.mode == "prefix" and not self.prefix:
            raise ValueError("prefix mode needs prefix")
        return self


async def _mail_create(ctx: NodeContext, p: MailCreateParams) -> NodeResult:
    try:
        from app.core.errors import AppError
        from app.modules.auth.models import User
        from app.modules.auth.principal import Principal, effective_plan
        from app.modules.mail import service
        from app.modules.mail.providers import get_provider
    except ImportError:  # pragma: no cover
        raise NodeError("The mail module is not installed") from None

    if not ctx.owner:
        raise NodeError("This workflow has no owner to create a mailbox for")
    with session_scope() as s:
        user = s.get(User, ctx.owner)
        if user is None or not user.is_active:
            raise NodeError("Workflow owner not found")
        owner = Principal(
            user_id=user.id,
            email=user.email,
            name=user.name,
            grants=[],
            plan=effective_plan(user),
        )
    domain = p.domain or (get_provider().domains[0] if get_provider().domains else "")
    if not domain:
        raise NodeError("No temp-mail domain is configured")
    local: str | None
    if p.mode == "random":
        local = None
    elif p.mode == "custom":
        local = p.local_part
    else:
        # keep the chosen prefix, append enough random hex to stay unique under the 63-char cap
        base = re.sub(r"[^a-z0-9._-]", "", p.prefix.lower()) or "m"
        if not base[0].isalnum():
            base = f"m{base}"
        room = max(4, 63 - len(base))
        local = f"{base}{secrets.token_hex((room + 1) // 2)[:room]}"
    try:
        box = await service.create(owner, local, domain)
    except AppError as e:
        raise NodeError(e.detail) from e
    ctx.log(f"Created mailbox {box.address}")
    return NodeResult(
        {
            "id": box.id,
            "address": box.address,
            "email": box.address,
            "local_part": box.local_part,
            "domain": box.domain,
        }
    )


class MailWaitParams(BaseModel):
    address: str = Field(min_length=3, max_length=160)
    subject_contains: str = Field(default="", max_length=200)  # keyword matched in subject or excerpt
    sender_contains: str = Field(default="", max_length=200)
    require_code: bool = True  # skip mail that has no extracted verification code
    timeout: int = Field(default=120, ge=5, le=1800)

    @field_validator("address", "subject_contains", "sender_contains", mode="before")
    @classmethod
    def _text(cls, v: Any) -> str:
        return to_text(v).strip()


async def _mail_wait(ctx: NodeContext, p: MailWaitParams) -> NodeResult:
    """Wait for matching mail in one of the owner's temp mailboxes and return the latest verification code."""
    try:
        from sqlmodel import col, select

        from app.core.errors import AppError
        from app.modules.mail import service
        from app.modules.mail.models import Mailbox, MailMessage
    except ImportError:  # pragma: no cover
        raise NodeError("The mail module is not installed") from None

    with session_scope() as s:
        box = s.exec(select(Mailbox).where(Mailbox.address == p.address.lower(), Mailbox.owner_id == ctx.owner)).first()
        if box is None:
            raise NodeError(f"{p.address} is not one of your mailboxes")
        box_id = box.id
    since = utcnow() - timedelta(seconds=5)
    deadline = asyncio.get_running_loop().time() + p.timeout
    ctx.log(f"Waiting for code at {p.address}")
    while True:
        try:
            await service.refresh(box_id, force=True)
        except AppError as e:
            ctx.log(f"Mailbox check failed: {e}")
        with session_scope() as s:
            q = select(MailMessage).where(MailMessage.mailbox_id == box_id, MailMessage.received_at >= since)
            for m in s.exec(q.order_by(col(MailMessage.received_at).desc())).all():
                needle = p.subject_contains.lower()
                hay = f"{m.subject}\n{m.excerpt or ''}".lower()
                if needle and needle not in hay:
                    continue
                if p.sender_contains.lower() not in m.sender.lower():
                    continue
                if p.require_code and not m.code:
                    continue
                return NodeResult(
                    {
                        "id": m.id,
                        "subject": m.subject,
                        "sender": m.sender,
                        "excerpt": m.excerpt,
                        "code": m.code,
                        "received_at": m.received_at.isoformat(),
                    }
                )
        if asyncio.get_running_loop().time() >= deadline:
            raise NodeError(f"No matching mail within {p.timeout}s")
        await asyncio.sleep(5)


NODE_TYPES: dict[str, NodeType] = {
    "trigger.manual": NodeType(RepeatParams, _trigger, trigger=True),
    "trigger.schedule": NodeType(ScheduleParams, _trigger, trigger=True),
    "trigger.webhook": NodeType(RepeatParams, _trigger, trigger=True),
    "http.request": NodeType(HttpParams, _http),
    "data.set": NodeType(SetParams, _set),
    "data.random": NodeType(RandomParams, _random),
    "data.save": NodeType(SaveParams, _save),
    "flow.if": NodeType(IfParams, _if, outputs=("true", "false")),
    "flow.loop": NodeType(LoopParams, _loop, outputs=("item", "done")),
    "flow.delay": NodeType(DelayParams, _delay),
    "flow.stop": NodeType(StopParams, _stop, outputs=()),
    "log": NodeType(LogParams, _log),
    "notify": NodeType(NotifyParams, _notify),
    "accounts.action": NodeType(AccountsParams, _accounts, permission="accounts.write"),
    "mail.create": NodeType(MailCreateParams, _mail_create, permission="mail.use"),
    "mail.wait": NodeType(MailWaitParams, _mail_wait, permission="mail.use"),
}

# browser steps live in their own file; registered here so every caller sees one list
from app.modules.workflows.browser import BROWSER_NODES  # noqa: E402

NODE_TYPES.update(BROWSER_NODES)
