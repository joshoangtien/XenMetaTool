"""Business logic, independent of HTTP — reusable from jobs and other modules."""

import logging

from sqlmodel import Session, func, select

from app.db import new_id, utcnow
from app.modules.accounts.models import PLATFORMS, Account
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
    a = Account(id=new_id(), **body.model_dump())
    s.add(a)
    s.commit()
    s.refresh(a)
    _changed("created", [a.id])
    return a


def reveal_password(a: Account, by: str) -> str | None:
    # audit trail: who saw which secret — never the secret itself
    log.info("password of account %s revealed to user %s", a.id, by)
    return a.password


def sync(s: Session, a: Account) -> Account:
    # Placeholder: a real sync would query the platform for quota/plan. For now just stamp the time.
    a.synced_at = utcnow()
    s.add(a)
    s.commit()
    s.refresh(a)
    _changed("updated", [a.id])
    return a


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
