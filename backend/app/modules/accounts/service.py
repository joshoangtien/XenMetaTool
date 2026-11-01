"""Business logic, independent of HTTP — reusable from jobs and other modules."""

import logging
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError
from sqlmodel import Session, col, func, select

from app.db import new_id, utcnow
from app.modules.accounts import catalog, totp, transfer
from app.modules.accounts.models import Account, AccountCategory, AccountCredential
from app.modules.accounts.platforms import ACCOUNT_TYPES, PLATFORMS, AccountView, ActionResult, PlatformError
from app.modules.accounts.schemas import MAX_TAGS, AccountIn, AccountPatch, BulkUpdateIn, ImportIn, ImportRow
from app.modules.tasks.models import Task
from app.modules.tasks.runner import classify, runner
from app.services.cache import get_cache
from app.services.events import get_bus

log = logging.getLogger(__name__)

ACTION_JOB = "accounts.action"
COUNTS_KEY = "accounts:counts"
COUNTS_TTL = 60


def _changed(action: str, ids: list[str]) -> None:
    get_cache().delete(COUNTS_KEY)
    get_bus().publish("accounts.changed", {"action": action, "ids": ids})


def counts_changed() -> None:
    get_cache().delete(COUNTS_KEY)


def account_list_changed() -> None:
    _changed("updated", [])


def list_accounts(s: Session, platform: str | None = None) -> list[Account]:
    q = select(Account).order_by(Account.used_since.desc())
    if platform:
        q = q.where(Account.platform == platform)
    return list(s.exec(q).all())


def counts(s: Session) -> dict[str, int]:
    def compute() -> dict[str, int]:
        rows = dict(s.exec(select(Account.platform, func.count()).group_by(Account.platform)).all())
        return {"all": sum(rows.values()), **{p: rows.get(p, 0) for p in PLATFORMS}}

    return get_cache().get_or_set(COUNTS_KEY, compute, COUNTS_TTL)


def create(s: Session, body: AccountIn) -> Account:
    catalog.check_category(s, body.platform, body.category_id)
    a = Account(id=new_id(), **body.model_dump(exclude={"credentials"}))
    s.add(a)
    s.flush()  # the credentials reference this row
    _store_credentials(s, a.id, body.credentials)
    s.commit()
    s.refresh(a)
    _changed("created", [a.id])
    return a


# ---- credentials ----


def credential_kinds(s: Session, account_ids: list[str] | None = None) -> dict[str, list[str]]:
    """Which secrets each account has. Selects `kind` only, so nothing is decrypted."""
    q = select(AccountCredential.account_id, AccountCredential.kind).order_by(col(AccountCredential.id))
    if account_ids is not None:
        q = q.where(col(AccountCredential.account_id).in_(account_ids))
    kinds: dict[str, list[str]] = {}
    for account_id, kind in s.exec(q).all():
        kinds.setdefault(account_id, []).append(kind)
    return kinds


def _store_credentials(s: Session, account_id: str, values: dict[str, str]) -> None:
    existing = {
        c.kind: c for c in s.exec(select(AccountCredential).where(AccountCredential.account_id == account_id)).all()
    }
    for kind, value in values.items():
        c = existing.get(kind) or AccountCredential(account_id=account_id, kind=kind, value=value)
        c.value, c.updated_at = value, utcnow()
        s.add(c)


def set_credential(s: Session, a: Account, kind: str, value: str) -> None:
    _store_credentials(s, a.id, {kind: value})
    s.commit()
    _changed("updated", [a.id])


def delete_credential(s: Session, a: Account, kind: str) -> bool:
    c = s.exec(select(AccountCredential).where(AccountCredential.account_id == a.id, AccountCredential.kind == kind))
    row = c.first()
    if row is None:
        return False
    s.delete(row)
    s.commit()
    _changed("updated", [a.id])
    return True


def reveal_credential(s: Session, a: Account, kind: str, by: str) -> str | None:
    row = s.exec(
        select(AccountCredential).where(AccountCredential.account_id == a.id, AccountCredential.kind == kind)
    ).first()
    if row is None:
        return None
    # audit trail: who saw which secret — never the secret itself
    log.info("%s of account %s revealed to user %s", kind, a.id, by)
    return row.value


def totp_code(s: Session, a: Account, by: str) -> tuple[str, int] | None:
    secret = reveal_credential(s, a, "totp_secret", by)
    return totp.code_at(secret) if secret else None


# ---- status by hand, tags, note ----


def _mark(a: Account, validity: str, reason: str | None) -> None:
    """Somebody looked at the account: that counts as a check, and settles any failed one."""
    a.validity, a.status_reason, a.check_error, a.checked_at = validity, reason, None, utcnow()
    if validity == "valid":
        a.last_alive_at = a.checked_at


def patch_account(s: Session, a: Account, body: AccountPatch) -> Account:
    if body.validity is not None:
        _mark(a, body.validity, body.status_reason)
    if body.tags is not None:
        a.tags = body.tags
    if body.note is not None:
        a.note = body.note
    if "category_id" in body.model_fields_set:
        catalog.check_category(s, a.platform, body.category_id)
        a.category_id = body.category_id
    s.add(a)
    s.commit()
    s.refresh(a)
    _changed("updated", [a.id])
    return a


def bulk_update(s: Session, body: BulkUpdateIn) -> int:
    rows = s.exec(select(Account).where(col(Account.id).in_(body.ids))).all()
    for a in rows:
        if "category_id" in body.model_fields_set:
            catalog.check_category(s, a.platform, body.category_id)
            a.category_id = body.category_id
        if body.validity is not None:
            _mark(a, body.validity, body.status_reason)
        if body.add_tags or body.remove_tags:
            kept = [t for t in a.tags if t not in body.remove_tags]
            a.tags = list(dict.fromkeys([*kept, *body.add_tags]))[:MAX_TAGS]
        s.add(a)
    s.commit()
    _changed("updated", [a.id for a in rows])
    return len(rows)


# ---- export / import ----


def export_rows(
    s: Session, ids: list[str] | None, platform: str | None, with_secrets: bool, by: str
) -> list[dict[str, Any]]:
    q = select(Account).order_by(Account.used_since.desc())
    if ids is not None:
        q = q.where(col(Account.id).in_(ids))
    if platform:
        q = q.where(Account.platform == platform)
    accounts = s.exec(q).all()
    names = {c.id: c.name for c in s.exec(select(AccountCategory)).all()}
    if not with_secrets:
        return [transfer.to_row(a, names) for a in accounts]

    wanted = {a.id for a in accounts}
    secrets: dict[str, dict[str, str]] = {}
    for c in s.exec(select(AccountCredential).order_by(col(AccountCredential.id))).all():
        if c.account_id in wanted:
            secrets.setdefault(c.account_id, {})[c.kind] = c.value
    # audit trail: who took which secrets out — never the secrets themselves
    log.warning("user %s exported %d accounts with their secrets", by, len(accounts))
    return [transfer.to_row(a, names, secrets.get(a.id, {})) for a in accounts]


@dataclass
class ImportPlan:
    """What a file would do. Preview and import share it, so the preview can't promise anything else."""

    total: int
    new: list[ImportRow] = field(default_factory=list)
    duplicates: list[tuple[ImportRow, Account]] = field(default_factory=list)
    errors: list[tuple[int, str]] = field(default_factory=list)
    ignored_columns: list[str] = field(default_factory=list)
    category_ids: dict[tuple[str, str], str] = field(default_factory=dict)  # (platform, name) → id


def _describe(e: ValidationError) -> str:
    # built from locations and rule messages only: pydantic's `input` could be a password
    parts = []
    for err in e.errors(include_input=False, include_context=False, include_url=False):
        where = ".".join(str(x) for x in err["loc"])
        message = err["msg"].removeprefix("Value error, ")
        parts.append(f"{where}: {message}" if where else message)
    return "; ".join(parts)[:300]


def plan_import(s: Session, body: ImportIn) -> ImportPlan:
    parsed = transfer.parse(body.content, body.format, body.columns, body.separator, body.platform)
    plan = ImportPlan(total=len(parsed.rows), ignored_columns=parsed.ignored_columns)
    plan.category_ids = {(c.platform, c.name): c.id for c in s.exec(select(AccountCategory)).all()}
    # the same address on a platform is the same account, whatever its case
    existing: dict[tuple[str, str], Account] = {}
    for a in s.exec(select(Account)).all():
        existing.setdefault((a.platform, a.email.lower()), a)

    seen: set[tuple[str, str]] = set()
    for line, raw in parsed.rows:
        try:
            row = ImportRow.model_validate(raw)
        except ValidationError as e:
            plan.errors.append((line, _describe(e)))
            continue
        if row.category and (row.platform, row.category) not in plan.category_ids:
            plan.errors.append((line, f"No category named {row.category!r} on this platform"))
            continue
        key = (row.platform, row.email.lower())
        if key in seen:
            plan.errors.append((line, "Repeats an account from earlier in this file"))
        elif key in existing:
            plan.duplicates.append((row, existing[key]))
        else:
            plan.new.append(row)
        seen.add(key)
    return plan


def run_import(s: Session, plan: ImportPlan, on_duplicate: str, by: str) -> tuple[int, int]:
    """Apply a plan in one transaction. Returns (created, updated)."""

    def category_id(row: ImportRow) -> str | None:
        return plan.category_ids.get((row.platform, row.category or ""))

    created = [
        Account(
            id=new_id(),
            category_id=category_id(row),
            **row.model_dump(exclude={"credentials", "category", "category_id"}, exclude_unset=True),
        )
        for row in plan.new
    ]
    s.add_all(created)
    s.flush()  # the credentials reference these rows
    for a, row in zip(created, plan.new, strict=True):
        s.add_all(AccountCredential(account_id=a.id, kind=k, value=v) for k, v in row.credentials.items())

    updated = 0
    if on_duplicate == "update":
        for row, a in plan.duplicates:
            # only what the file gives: a value it leaves out is kept
            for name in row.model_fields_set - {"platform", "email", "credentials", "category", "category_id"}:
                setattr(a, name, getattr(row, name))
            if "category" in row.model_fields_set:
                a.category_id = category_id(row)
            s.add(a)
            _store_credentials(s, a.id, row.credentials)
            updated += 1
    s.commit()
    log.info("user %s imported accounts: %d created, %d updated", by, len(created), updated)
    _changed("imported", [])
    return len(created), updated


# ---- platform actions ----


def _apply(a: Account, result: ActionResult) -> None:
    for name in ("validity", "usage", "expires_at"):
        value = getattr(result, name)
        if value is not None:
            setattr(a, name, value)
    if result.plan in ACCOUNT_TYPES:  # an admin may have removed the type the plugin knows
        a.plan = result.plan
    a.check_error = None
    a.checked_at = a.synced_at = utcnow()
    if result.validity is not None:
        a.status_reason = None
    if result.validity == "valid":
        a.last_alive_at = a.checked_at


async def run_action(s: Session, a: Account, action_id: str) -> ActionResult:
    """Run a plugin action and store what it reports. Raises PlatformError, with the failure also kept on the row."""
    plugin = PLATFORMS[a.platform]
    rows = s.exec(select(AccountCredential).where(AccountCredential.account_id == a.id)).all()
    view = AccountView(email=a.email, credentials={c.kind: c.value for c in rows})
    s.commit()  # don't hold a transaction open across a network call

    try:
        result = await plugin.run_action(action_id, view)
    except Exception as e:  # noqa: BLE001 — a plugin failure must not lose the account's state
        safe = isinstance(e, PlatformError)
        if not safe:
            # the type only: the message of an unknown exception could carry a token
            log.error("action %s on account %s failed: %s", action_id, a.id, type(e).__name__)
        message = str(e)[:500] if safe else "Action failed"
        a.check_error, a.checked_at = message, utcnow()
        s.add(a)
        s.commit()
        _changed("updated", [a.id])
        category, transient = classify(e)
        raise PlatformError(message, category, transient) from e

    _apply(a, result)
    _store_credentials(s, a.id, result.credentials)
    s.add(a)
    s.commit()
    s.refresh(a)
    _changed("updated", [a.id])
    return result


def start_bulk_action(s: Session, ids: list[str], action_id: str, language: str, by: str) -> tuple[list[Task], int]:
    """One queued task per platform, so the platform limit applies. Accounts without this action are left out.
    Returns the tasks and how many accounts were left out."""
    by_platform: dict[str, list[str]] = {}
    accounts = s.exec(select(Account).where(col(Account.id).in_(ids))).all()
    for a in accounts:
        plugin = PLATFORMS.get(a.platform)
        # a banned account stays banned: checking it again only adds noise. It can still be checked one at a time.
        if a.validity != "banned" and plugin and any(x.id == action_id for x in plugin.actions):
            by_platform.setdefault(a.platform, []).append(a.id)

    tasks = []
    for platform, account_ids in by_platform.items():
        plugin = PLATFORMS[platform]
        action = next(x for x in plugin.actions if x.id == action_id)
        label = action.labels.get(language.split("-")[0]) or action.labels.get("en") or action.id
        params = {"platform": platform, "action": action_id, "ids": account_ids}
        tasks.append(runner.submit(ACTION_JOB, f"{plugin.label}: {label} ({len(account_ids)})", params, created_by=by))
    return tasks, len(ids) - sum(len(x) for x in by_platform.values())


def logout(s: Session, a: Account) -> Account:
    # Placeholder: drop the local session; the account is marked locked until used again.
    a.state = "locked"
    s.add(a)
    s.commit()
    s.refresh(a)
    _changed("updated", [a.id])
    return a


def delete_many(s: Session, ids: list[str]) -> int:
    rows = s.exec(select(Account).where(Account.id.in_(ids))).all()
    for a in rows:
        s.delete(a)
    s.commit()
    _changed("deleted", [a.id for a in rows])
    return len(rows)
