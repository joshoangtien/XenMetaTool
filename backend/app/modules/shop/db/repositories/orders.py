from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import Order, OrderStatus


class OrderRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, order_id: int) -> Order | None:
        return await self.session.get(Order, order_id)

    async def get_by_code(self, code: str) -> Order | None:
        stmt = select(Order).where(Order.code == code.upper())
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_by_user(self, user_id: int, *, offset: int = 0, limit: int = 10) -> list[Order]:
        stmt = select(Order).where(Order.user_id == user_id).order_by(Order.id.desc()).offset(offset).limit(limit)
        return list((await self.session.execute(stmt)).scalars())

    async def count_by_user(self, user_id: int) -> int:
        stmt = select(func.count(Order.id)).where(Order.user_id == user_id)
        return (await self.session.execute(stmt)).scalar_one()

    async def list_pending(self, limit: int = 20) -> list[Order]:
        stmt = select(Order).where(Order.status == OrderStatus.PENDING).order_by(Order.id).limit(limit)
        return list((await self.session.execute(stmt)).scalars())

    async def revenue_since(self, since: datetime | None = None) -> tuple[int, int]:
        """Trả về (số đơn, doanh thu) của các đơn đã hoàn thành."""
        stmt = select(func.count(Order.id), func.coalesce(func.sum(Order.total), 0)).where(
            Order.status == OrderStatus.COMPLETED
        )
        if since is not None:
            stmt = stmt.where(Order.created_at >= since)
        count, total = (await self.session.execute(stmt)).one()
        return int(count), int(total)
