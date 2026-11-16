from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, func, select, update

from app.core.errors import AppError
from app.core.plans import PLANS, get_plan
from app.db import new_id, utcnow
from app.modules.auth.models import User
from app.modules.auth.principal import effective_plan
from app.modules.auth.service import touch_user
from app.modules.licenses import keys
from app.modules.licenses.models import LicenseKey, LicenseRedemption
from app.services.events import get_bus

MAX_BATCH = 100
INVALID = AppError(400, "This key is invalid, expired or already used", "invalid_key")


def generate(
    s: Session,
    *,
    plan: str,
    duration_days: int | None,
    max_uses: int,
    count: int,
    expires_at: datetime | None,
    note: str,
    created_by: str | None,
) -> list[tuple[str, LicenseKey]]:
    """→ [(plaintext key, row)]. The plaintext is returned once and never stored."""
    if plan not in PLANS or get_plan(plan).rank == 0:
        raise AppError(
            422, f"Keys must upgrade to a paid plan: {', '.join(p for p in PLANS if PLANS[p].rank)}", "bad_plan"
        )
    if not 1 <= count <= MAX_BATCH:
        raise AppError(422, f"count must be 1..{MAX_BATCH}", "bad_count")
    out = []
    for _ in range(count):
        key = keys.generate()
        row = LicenseKey(
            id=new_id(),
            key_hash=keys.hash_key(keys.normalize(key) or ""),
            display=keys.display_prefix(key),
            plan=plan,
            duration_days=duration_days,
            max_uses=max_uses,
            expires_at=expires_at,
            note=note,
            created_by=created_by,
        )
        s.add(row)
        out.append((key, row))
    s.commit()
    get_bus().publish("licenses.changed", {"action": "created", "count": count})
    return out


def plan_expiry(
    current: str, target: str, user_expires: datetime | None, duration_days: int | None, now: datetime
) -> datetime | None:
    """Plan expiry after redeeming: same plan → extend from the current expiry; upgrade → starts now.
    Shared with the Telegram shop (which redeems keys from the bot)."""
    if current == target and user_expires is None:
        return None  # already lifetime on this plan
    if duration_days is None:
        return None
    base = user_expires if current == target and user_expires and user_expires > now else now
    return base + timedelta(days=duration_days)


def redeem(s: Session, user: User, raw_key: str) -> LicenseRedemption:
    body = keys.normalize(raw_key)
    if body is None:
        raise INVALID
    now = utcnow()
    key = s.exec(select(LicenseKey).where(LicenseKey.key_hash == keys.hash_key(body))).first()
    if not key or key.revoked_at or (key.expires_at and key.expires_at <= now):
        raise INVALID
    if s.exec(
        select(LicenseRedemption).where(LicenseRedemption.key_id == key.id, LicenseRedemption.user_id == user.id)
    ).first():
        raise AppError(409, "You have already used this key", "already_redeemed")

    current = effective_plan(user, now)
    target = get_plan(key.plan)
    if get_plan(current).rank > target.rank:
        raise AppError(409, f"Your current plan ({current}) is already higher than {target.id}", "downgrade")

    # claim one use atomically — two people racing for the last use can't both win
    claimed = s.exec(
        update(LicenseKey)
        .where(col(LicenseKey.id) == key.id, col(LicenseKey.uses) < col(LicenseKey.max_uses))
        .values(uses=LicenseKey.uses + 1)
    ).rowcount
    if not claimed:
        s.rollback()
        raise INVALID

    expires = plan_expiry(current, target.id, user.plan_expires_at, key.duration_days, now)

    red = LicenseRedemption(
        id=new_id(), key_id=key.id, user_id=user.id, plan=target.id, previous_plan=current, plan_expires_at=expires
    )
    user.plan, user.plan_expires_at = target.id, expires
    s.add(user)
    s.add(red)
    try:
        s.commit()
    except IntegrityError:  # same user, same key, concurrent request
        s.rollback()
        raise AppError(409, "You have already used this key", "already_redeemed") from None
    s.refresh(red)
    touch_user(s, user.id)
    get_bus().publish("licenses.changed", {"action": "redeemed", "id": key.id})
    return red


def revoke(s: Session, key: LicenseKey) -> None:
    """Stops future redemptions; plans already granted stay (revoke the user's plan separately if needed)."""
    key.revoked_at = key.revoked_at or utcnow()
    s.add(key)
    s.commit()
    get_bus().publish("licenses.changed", {"action": "revoked", "id": key.id})


def list_keys(s: Session, status: str = "", limit: int = 100, offset: int = 0) -> tuple[list[LicenseKey], int]:
    now = utcnow()
    stmt, count = select(LicenseKey), select(func.count()).select_from(LicenseKey)
    cond = None
    if status == "active":
        cond = (
            col(LicenseKey.revoked_at).is_(None)
            & (col(LicenseKey.uses) < col(LicenseKey.max_uses))
            & (col(LicenseKey.expires_at).is_(None) | (col(LicenseKey.expires_at) > now))
        )
    elif status == "used":
        cond = col(LicenseKey.uses) >= col(LicenseKey.max_uses)
    elif status == "revoked":
        cond = col(LicenseKey.revoked_at).is_not(None)
    if cond is not None:
        stmt, count = stmt.where(cond), count.where(cond)
    rows = s.exec(stmt.order_by(col(LicenseKey.created_at).desc()).offset(offset).limit(limit)).all()
    return list(rows), s.exec(count).one()


def key_view(k: LicenseKey) -> dict:
    now = utcnow()
    status = (
        "revoked"
        if k.revoked_at
        else "used"
        if k.uses >= k.max_uses
        else "expired"
        if k.expires_at and k.expires_at <= now
        else "active"
    )
    return {**k.model_dump(exclude={"key_hash"}), "status": status}
