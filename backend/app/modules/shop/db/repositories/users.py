from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import User


class UserRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: int, *, for_update: bool = False) -> User | None:
        if for_update:
            stmt = select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True)
            return (await self.session.execute(stmt)).scalar_one_or_none()
        return await self.session.get(User, user_id)

    async def get_by_username(self, username: str) -> User | None:
        stmt = select(User).where(func.lower(User.username) == username.lstrip("@").lower())
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def set_banned(self, user_id: int, banned: bool) -> bool:
        result = await self.session.execute(update(User).where(User.id == user_id).values(is_banned=banned))
        return result.rowcount > 0

    async def count(self) -> int:
        return (await self.session.execute(select(func.count(User.id)))).scalar_one()

    async def count_referrals(self, user_id: int) -> int:
        stmt = select(func.count(User.id)).where(User.referrer_id == user_id)
        return (await self.session.execute(stmt)).scalar_one()

    async def iter_active_ids(self, batch: int = 1000):
        last_id = 0
        while True:
            stmt = select(User.id).where(User.is_banned.is_(False), User.id > last_id).order_by(User.id).limit(batch)
            ids = list((await self.session.execute(stmt)).scalars())
            if not ids:
                return
            for uid in ids:
                yield uid
            last_id = ids[-1]
