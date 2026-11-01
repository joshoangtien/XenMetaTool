"""What admins configure: platforms, account types, and a platform's categories.

The database is the source of truth. `PLATFORMS` and `ACCOUNT_TYPES` are the running copy, reloaded on every change
(on all instances, through the event bus), because validation and jobs read them without a session. Behaviour stays
in code: a platform whose key has a plugin keeps that plugin's actions, whatever its label or colour become.
"""

import asyncio
import logging
from dataclasses import replace

from sqlmodel import Session, col, func, select, update

from app.core.errors import AppError
from app.db import session_scope
from app.modules.accounts.models import Account, AccountCategory, AccountType, PlatformDef
from app.modules.accounts.platforms import ACCOUNT_TYPES, PLATFORMS, PlatformPlugin
from app.modules.accounts.platforms.catalog import INSTALLED
from app.modules.accounts.schemas import CategoryIn, PlatformDefIn, TypeIn
from app.services.events import Subscription, get_bus

log = logging.getLogger(__name__)

EVENT = "accounts.catalog"
PLUGINS: dict[str, PlatformPlugin] = {p.key: p for p in INSTALLED}


def reload(s: Session) -> None:
    fresh: dict[str, PlatformPlugin] = {}
    for r in s.exec(select(PlatformDef).order_by(col(PlatformDef.position), col(PlatformDef.label))).all():
        base = PLUGINS.get(r.key) or PlatformPlugin(key=r.key, label=r.label, color=r.color)
        fresh[r.key] = replace(
            base,
            label=r.label,
            color=r.color,
            url=r.url,
            billing_url=r.billing_url,
            credentials=tuple(r.credentials),
        )
    # in place: other modules hold a reference to these
    PLATFORMS.clear()
    PLATFORMS.update(fresh)
    ACCOUNT_TYPES.clear()
    ACCOUNT_TYPES.update(s.exec(select(AccountType.key)).all())


def _changed(s: Session) -> None:
    reload(s)
    get_bus().publish(EVENT, {})


# ---- keeping other instances in step ----

_listener: asyncio.Task | None = None
_subscription: Subscription | None = None


async def _listen(sub: Subscription) -> None:
    async for _ in sub:
        with session_scope() as s:
            reload(s)


async def start() -> None:
    global _listener, _subscription
    with session_scope() as s:
        reload(s)
    _subscription = get_bus().subscribe(EVENT)
    _listener = asyncio.create_task(_listen(_subscription))


async def stop() -> None:
    global _listener, _subscription
    if _subscription:
        _subscription.close()
    if _listener:
        _listener.cancel()
        await asyncio.gather(_listener, return_exceptions=True)
    _listener = _subscription = None


# ---- reading ----


def list_types(s: Session) -> list[AccountType]:
    return list(s.exec(select(AccountType).order_by(col(AccountType.position), col(AccountType.label))).all())


def list_categories(s: Session) -> list[AccountCategory]:
    q = select(AccountCategory).order_by(col(AccountCategory.position), col(AccountCategory.name))
    return list(s.exec(q).all())


def check_category(s: Session, platform: str, category_id: str | None) -> None:
    """A category belongs to one platform: an account can only be filed under its own platform's."""
    if category_id is None:
        return
    c = s.get(AccountCategory, category_id)
    if c is None or c.platform != platform:
        raise AppError(422, "This category does not belong to that platform", "invalid_category")


def _in_use(count: int) -> AppError:
    return AppError(409, f"{count} accounts still use this", "catalog_in_use")


def _taken(what: str) -> AppError:
    return AppError(409, f"{what} already exists", "catalog_exists")


# ---- platforms ----


def create_platform(s: Session, body: PlatformDefIn) -> PlatformDef:
    if s.get(PlatformDef, body.key):
        raise _taken(body.key)
    row = PlatformDef(**body.model_dump())
    s.add(row)
    s.commit()
    s.refresh(row)
    _changed(s)
    return row


def update_platform(s: Session, key: str, body: PlatformDefIn) -> PlatformDef | None:
    row = s.get(PlatformDef, key)
    if row is None:
        return None
    for name, value in body.model_dump(exclude={"key"}).items():  # the key is what accounts refer to: it never changes
        setattr(row, name, value)
    s.add(row)
    s.commit()
    s.refresh(row)
    _changed(s)
    return row


def delete_platform(s: Session, key: str) -> bool:
    row = s.get(PlatformDef, key)
    if row is None:
        return False
    used = s.exec(select(func.count()).select_from(Account).where(Account.platform == key)).one()
    if used:
        raise _in_use(used)
    for c in s.exec(select(AccountCategory).where(AccountCategory.platform == key)).all():
        s.delete(c)
    s.delete(row)
    s.commit()
    _changed(s)
    return True


# ---- types ----


def create_type(s: Session, body: TypeIn) -> AccountType:
    if s.get(AccountType, body.key):
        raise _taken(body.key)
    row = AccountType(**body.model_dump())
    s.add(row)
    s.commit()
    s.refresh(row)
    _changed(s)
    return row


def update_type(s: Session, key: str, body: TypeIn) -> AccountType | None:
    row = s.get(AccountType, key)
    if row is None:
        return None
    for name, value in body.model_dump(exclude={"key"}).items():
        setattr(row, name, value)
    s.add(row)
    s.commit()
    s.refresh(row)
    _changed(s)
    return row


def delete_type(s: Session, key: str) -> bool:
    row = s.get(AccountType, key)
    if row is None:
        return False
    used = s.exec(select(func.count()).select_from(Account).where(Account.plan == key)).one()
    if used:
        raise _in_use(used)
    s.delete(row)
    s.commit()
    _changed(s)
    return True


# ---- categories ----


def _name_taken(s: Session, platform: str, name: str, other_than: str | None = None) -> bool:
    q = select(AccountCategory).where(AccountCategory.platform == platform, AccountCategory.name == name)
    row = s.exec(q).first()
    return row is not None and row.id != other_than


def create_category(s: Session, category_id: str, body: CategoryIn) -> AccountCategory:
    if body.platform not in PLATFORMS:
        raise AppError(422, f"Unknown platform {body.platform!r}", "invalid_platform")
    if _name_taken(s, body.platform, body.name):
        raise _taken(body.name)
    row = AccountCategory(id=category_id, **body.model_dump())
    s.add(row)
    s.commit()
    s.refresh(row)
    _changed(s)
    return row


def update_category(s: Session, category_id: str, body: CategoryIn) -> AccountCategory | None:
    row = s.get(AccountCategory, category_id)
    if row is None:
        return None
    if body.platform != row.platform:  # its accounts are on the old platform
        raise AppError(422, "A category cannot move to another platform", "invalid_category")
    if _name_taken(s, row.platform, body.name, other_than=row.id):
        raise _taken(body.name)
    row.name, row.position = body.name, body.position
    s.add(row)
    s.commit()
    s.refresh(row)
    _changed(s)
    return row


def delete_category(s: Session, category_id: str) -> bool:
    """Its accounts stay, uncategorised."""
    row = s.get(AccountCategory, category_id)
    if row is None:
        return False
    s.exec(update(Account).where(col(Account.category_id) == category_id).values(category_id=None))
    s.delete(row)
    s.commit()
    _changed(s)
    return True
