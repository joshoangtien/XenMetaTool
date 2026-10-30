"""Business logic, independent of HTTP — reusable from jobs and other modules."""

import logging

from sqlmodel import Session, col, func, select

from app.db import new_id, utcnow
from app.modules.accounts.models import Account, AccountCredential
from app.modules.accounts.platforms import PLATFORMS, AccountView, ActionResult, PlatformError
from app.modules.accounts.schemas import AccountIn
from app.services.cache import get_cache
from app.services.events import get_bus

log = logging.getLogger(__name__)

COUNTS_KEY = "accounts:counts"
COUNTS_TTL = 60


def _changed(action: str, ids: list[str]) -> None:
    get_cache().delete(COUNTS_KEY)
    get_bus().publish("accounts.changed", {"action": action, "ids": ids})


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


# ---- platform actions ----


def _apply(a: Account, result: ActionResult) -> None:
    for name in ("validity", "plan", "usage", "expires_at"):
        value = getattr(result, name)
        if value is not None:
            setattr(a, name, value)
    a.check_error = None
    a.checked_at = a.synced_at = utcnow()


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
        raise PlatformError(message) from e

    _apply(a, result)
    _store_credentials(s, a.id, result.credentials)
    s.add(a)
    s.commit()
    s.refresh(a)
    _changed("updated", [a.id])
    return result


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
