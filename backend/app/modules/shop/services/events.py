from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import Event, EventType
from app.modules.shop.services.errors import ServiceError


class EventInvalid(ServiceError):
    pass


async def active_events(session: AsyncSession, event_type: EventType | None = None) -> list[Event]:
    now = datetime.now(UTC)
    stmt = select(Event).where(Event.is_active.is_(True), Event.starts_at <= now, Event.ends_at > now)
    if event_type is not None:
        stmt = stmt.where(Event.type == event_type)
    return list((await session.execute(stmt.order_by(Event.ends_at))).scalars())


async def sale_percent(session: AsyncSession, category_id: int | None) -> int:
    """% giảm cao nhất đang áp dụng cho danh mục (sự kiện toàn shop hoặc đúng danh mục).
    Sản phẩm không danh mục (category_id=None) chỉ nhận sale toàn shop."""
    now = datetime.now(UTC)
    stmt = select(Event.percent).where(
        Event.type == EventType.SALE,
        Event.is_active.is_(True),
        Event.starts_at <= now,
        Event.ends_at > now,
        or_(Event.category_id.is_(None), Event.category_id == category_id)
        if category_id is not None
        else Event.category_id.is_(None),
    )
    percents = list((await session.execute(stmt)).scalars())
    return max(percents, default=0)


async def sale_percents(session: AsyncSession) -> tuple[int, dict[int, int]]:
    """(% sale toàn shop, {category_id: % sale riêng}) đang chạy — tính giá cho cả danh sách 1 lần."""
    shop_wide = 0
    per_category: dict[int, int] = {}
    for e in await active_events(session, EventType.SALE):
        if e.category_id is None:
            shop_wide = max(shop_wide, e.percent)
        else:
            per_category[e.category_id] = max(per_category.get(e.category_id, 0), e.percent)
    return shop_wide, per_category


def product_sale(product, sales: tuple[int, dict[int, int]]) -> int:
    shop_wide, per_category = sales
    return max(shop_wide, per_category.get(product.category_id, 0) if product.category_id else 0)


async def topup_bonus_percent(session: AsyncSession) -> int:
    events = await active_events(session, EventType.TOPUP_BONUS)
    return max((e.percent for e in events), default=0)


def validate_event(event_type: EventType, percent: int, starts_at: datetime, ends_at: datetime) -> None:
    limit = 90 if event_type == EventType.SALE else 200
    if not 1 <= percent <= limit:
        raise EventInvalid(f"Phần trăm phải từ 1 đến {limit}")
    if ends_at <= starts_at:
        raise EventInvalid("Thời gian kết thúc phải sau thời gian bắt đầu")
