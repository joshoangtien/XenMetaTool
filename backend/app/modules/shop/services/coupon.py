from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import Coupon, CouponUsage
from app.modules.shop.services.errors import CouponInvalid


def _as_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


async def get_valid_coupon(session: AsyncSession, code: str, user_id: int, *, for_update: bool = False) -> Coupon:
    stmt = select(Coupon).where(Coupon.code == code.strip().upper())
    if for_update:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    coupon = (await session.execute(stmt)).scalar_one_or_none()

    if coupon is None or not coupon.is_active or (coupon.owner_user_id and coupon.owner_user_id != user_id):
        raise CouponInvalid("Mã giảm giá không tồn tại")
    if coupon.expires_at and _as_aware(coupon.expires_at) < datetime.now(UTC):
        raise CouponInvalid("Mã giảm giá đã hết hạn")
    if coupon.max_uses is not None and coupon.used_count >= coupon.max_uses:
        raise CouponInvalid("Mã giảm giá đã hết lượt dùng")

    used = await session.execute(
        select(CouponUsage.id).where(CouponUsage.coupon_id == coupon.id, CouponUsage.user_id == user_id)
    )
    if used.first() is not None:
        raise CouponInvalid("Bạn đã dùng mã này rồi")
    return coupon


def calc_discount(subtotal: int, percent: int) -> int:
    return subtotal * percent // 100


async def create_coupon(
    session: AsyncSession,
    code: str,
    percent: int,
    max_uses: int | None = None,
    expires_at: datetime | None = None,
) -> Coupon:
    if not 1 <= percent <= 100:
        raise CouponInvalid("Phần trăm giảm phải từ 1 đến 100")
    coupon = Coupon(code=code.strip().upper(), percent=percent, max_uses=max_uses, expires_at=expires_at)
    session.add(coupon)
    await session.flush()
    return coupon


async def find_personal_coupon(session: AsyncSession, user_id: int) -> Coupon | None:
    """Mã cá nhân còn dùng được của user (vd mã chào mừng) — để tự áp vào đơn."""
    now = datetime.now(UTC)
    stmt = (
        select(Coupon)
        .where(
            Coupon.owner_user_id == user_id,
            Coupon.is_active.is_(True),
            (Coupon.max_uses.is_(None)) | (Coupon.used_count < Coupon.max_uses),
            (Coupon.expires_at.is_(None)) | (Coupon.expires_at > now),
        )
        .order_by(Coupon.percent.desc())
        .limit(1)
    )
    coupon = (await session.execute(stmt)).scalar_one_or_none()
    if coupon is None:
        return None
    try:
        return await get_valid_coupon(session, coupon.code, user_id)
    except CouponInvalid:
        return None
