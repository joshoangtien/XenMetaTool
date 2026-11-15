"""Giới thiệu bạn bè.

Chống lạm dụng mà vẫn giữ chân khách:
- basis="purchase" (mặc định): hoa hồng tính trên ĐƠN MUA ĐÃ THANH TOÁN của người được mời (không trả cho tiền nạp
  rồi để đó); đơn bị hủy + hoàn tiền thì thu hồi hoa hồng. basis="topup": tính trên mỗi lần nạp (kiểu cũ).
- window_days: chỉ tính trong N ngày đầu kể từ khi người được mời tham gia (0 = mãi mãi).
- min_amount: đơn/lần nạp nhỏ hơn mức này không tính.
- Người mới vào bằng link nhận mã chào mừng giảm welcome_percent% (1 lần, chỉ chủ mã dùng được, có hạn).
- Hoa hồng nằm trong ví shop (không rút tiền mặt) -> tự giới thiệu chính mình tối đa chỉ = giảm giá X%.
"""

import secrets
import string
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import Coupon, Order, Transaction, TransactionType, User
from app.modules.shop.services import wallet
from app.modules.shop.services.errors import ServiceError
from app.modules.shop.services.settings_store import get_setting, set_setting

KEY = "referral"
BASIS_PURCHASE = "purchase"
BASIS_TOPUP = "topup"


def _defaults(default_percent: int) -> dict:
    return {
        "enabled": default_percent > 0,
        "percent": default_percent,
        "basis": BASIS_PURCHASE,
        "window_days": 90,
        "min_amount": 0,
        "welcome_percent": 0,
        "welcome_days": 30,
    }


async def get_config(session: AsyncSession, default_percent: int = 0) -> dict:
    """Cấu hình trong DB (web admin) ưu tiên; chưa cấu hình thì dùng REFERRAL_PERCENT trong .env."""
    return await get_setting(session, KEY, _defaults(default_percent))


async def effective_percent(session: AsyncSession, default_percent: int = 0) -> int:
    cfg = await get_config(session, default_percent)
    return int(cfg["percent"]) if cfg["enabled"] else 0


async def update_config(
    session: AsyncSession,
    *,
    enabled: bool,
    percent: int,
    basis: str = BASIS_PURCHASE,
    window_days: int = 90,
    min_amount: int = 0,
    welcome_percent: int = 0,
    welcome_days: int = 30,
) -> dict:
    if not 0 <= percent <= 50:
        raise ServiceError("Phần trăm hoa hồng phải từ 0 đến 50")
    if basis not in (BASIS_PURCHASE, BASIS_TOPUP):
        raise ServiceError("Cách tính hoa hồng không hợp lệ")
    if not 0 <= window_days <= 3650:
        raise ServiceError("Thời gian hưởng phải từ 0 đến 3650 ngày (0 = không giới hạn)")
    if min_amount < 0:
        raise ServiceError("Mức tối thiểu không được âm")
    if not 0 <= welcome_percent <= 50:
        raise ServiceError("Mã chào mừng phải giảm từ 0 đến 50%")
    if not 1 <= welcome_days <= 365:
        raise ServiceError("Hạn dùng mã chào mừng phải từ 1 đến 365 ngày")
    cfg = {
        "enabled": enabled,
        "percent": percent,
        "basis": basis,
        "window_days": window_days,
        "min_amount": min_amount,
        "welcome_percent": welcome_percent,
        "welcome_days": welcome_days,
    }
    await set_setting(session, KEY, cfg)
    await session.commit()
    return cfg


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


async def _eligible(session: AsyncSession, cfg: dict, referee: User | None, amount: int) -> User | None:
    """Trả về người giới thiệu nếu giao dịch này được tính hoa hồng."""
    if not cfg["enabled"] or int(cfg["percent"]) <= 0 or referee is None or not referee.referrer_id:
        return None
    if amount < int(cfg["min_amount"]):
        return None
    window = int(cfg["window_days"])
    if window and _aware(referee.created_at) + timedelta(days=window) < datetime.now(UTC):
        return None
    referrer = await session.get(User, referee.referrer_id)
    if referrer is None or referrer.is_banned:
        return None
    return referrer


async def credit_topup_commission(
    session: AsyncSession, referee: User, amount: int, payment_id: int, default_percent: int = 0
) -> tuple[int, int] | None:
    """Dùng trong transaction nạp tiền (KHÔNG commit). Chỉ chạy khi basis = topup."""
    cfg = await get_config(session, default_percent)
    if cfg["basis"] != BASIS_TOPUP:
        return None
    referrer = await _eligible(session, cfg, referee, amount)
    bonus = amount * int(cfg["percent"]) // 100 if referrer else 0
    if bonus <= 0:
        return None
    await wallet.change_balance(
        session,
        referrer.id,
        bonus,
        TransactionType.REFERRAL,
        ref=f"payment:{payment_id}",
        note=f"Hoa hồng từ {referee.id}",
    )
    return referrer.id, bonus


def _order_ref(order_id: int) -> str:
    return f"order:{order_id}"


async def reward_order(session: AsyncSession, order_id: int, default_percent: int = 0) -> tuple[int, int] | None:
    """Gọi SAU khi đơn đã thanh toán và commit. Transaction riêng, idempotent (mỗi đơn trả 1 lần).
    Trả về (người giới thiệu, hoa hồng) hoặc None."""
    try:
        cfg = await get_config(session, default_percent)
        if cfg["basis"] != BASIS_PURCHASE:
            return None
        order = await session.get(Order, order_id)
        if order is None or order.total <= 0:
            return None
        referee = await session.get(User, order.user_id)
        referrer = await _eligible(session, cfg, referee, order.total)
        if referrer is None:
            return None
        paid_before = await session.execute(
            select(Transaction.id).where(
                Transaction.type == TransactionType.REFERRAL, Transaction.ref == _order_ref(order.id)
            )
        )
        if paid_before.first() is not None:
            return None
        bonus = order.total * int(cfg["percent"]) // 100
        if bonus <= 0:
            return None
        await wallet.change_balance(
            session,
            referrer.id,
            bonus,
            TransactionType.REFERRAL,
            ref=_order_ref(order.id),
            note=f"Hoa hồng đơn {order.code} của {referee.id}",
        )
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return referrer.id, bonus


async def clawback_order(session: AsyncSession, order_id: int) -> tuple[int, int] | None:
    """Đơn bị hủy + hoàn tiền: thu hồi hoa hồng đã trả (KHÔNG commit, chạy trong transaction hủy đơn).
    Cho phép số dư âm: người giới thiệu phải nạp bù trước khi mua tiếp."""
    rows = await session.execute(
        select(Transaction).where(
            Transaction.type == TransactionType.REFERRAL,
            Transaction.ref.in_([_order_ref(order_id), f"{_order_ref(order_id)}:clawback"]),
        )
    )
    txs = list(rows.scalars())
    paid = [t for t in txs if t.amount > 0]
    if not paid or any(t.amount < 0 for t in txs):
        return None
    tx = paid[0]
    await wallet.change_balance(
        session,
        tx.user_id,
        -tx.amount,
        TransactionType.REFERRAL,
        ref=f"{_order_ref(order_id)}:clawback",
        note="Thu hồi hoa hồng (đơn bị hủy)",
        allow_negative=True,
    )
    return tx.user_id, tx.amount


async def create_welcome_coupon(session: AsyncSession, user: User, default_percent: int = 0) -> Coupon | None:
    """Mã giảm giá 1 lần cho người mới vào bằng link giới thiệu (chỉ chủ mã dùng được). KHÔNG commit."""
    cfg = await get_config(session, default_percent)
    pct = int(cfg["welcome_percent"])
    if not cfg["enabled"] or pct <= 0 or not user.referrer_id:
        return None
    code = "WC" + "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(8))
    coupon = Coupon(
        code=code,
        percent=pct,
        max_uses=1,
        owner_user_id=user.id,
        expires_at=datetime.now(UTC) + timedelta(days=int(cfg["welcome_days"])),
    )
    session.add(coupon)
    await session.flush()
    return coupon


async def stats(session: AsyncSession, user_id: int) -> tuple[int, int]:
    """(số người đã mời, tổng hoa hồng thực nhận — đã trừ phần bị thu hồi)."""
    count = (await session.execute(select(func.count(User.id)).where(User.referrer_id == user_id))).scalar_one()
    earned = (
        await session.execute(
            select(func.coalesce(func.sum(Transaction.amount), 0)).where(
                Transaction.user_id == user_id, Transaction.type == TransactionType.REFERRAL
            )
        )
    ).scalar_one()
    return int(count), int(earned)


async def top_referrers(session: AsyncSession, limit: int = 20) -> list[dict]:
    referrals = (
        select(User.referrer_id.label("uid"), func.count(User.id).label("cnt"))
        .where(User.referrer_id.is_not(None))
        .group_by(User.referrer_id)
        .subquery()
    )
    earned = (
        select(Transaction.user_id.label("uid"), func.sum(Transaction.amount).label("amt"))
        .where(Transaction.type == TransactionType.REFERRAL)
        .group_by(Transaction.user_id)
        .subquery()
    )
    stmt = (
        select(User.id, User.full_name, User.username, referrals.c.cnt, func.coalesce(earned.c.amt, 0))
        .join(referrals, referrals.c.uid == User.id)
        .outerjoin(earned, earned.c.uid == User.id)
        .order_by(referrals.c.cnt.desc(), User.id)
        .limit(limit)
    )
    return [
        {"id": uid, "full_name": name, "username": username, "referrals": int(cnt), "earned": int(amt)}
        for uid, name, username, cnt, amt in (await session.execute(stmt)).all()
    ]
