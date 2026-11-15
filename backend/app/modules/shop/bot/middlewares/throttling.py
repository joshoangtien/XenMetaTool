import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Update
from aiogram.types import User as TgUser
from redis.asyncio import Redis

from app.modules.shop.bot import texts


class ThrottlingMiddleware(BaseMiddleware):
    """Giới hạn mỗi user 1 update / `rate` giây. Dùng Redis nếu có, không thì bộ nhớ trong."""

    def __init__(self, rate: float, redis: Redis | None = None, exempt_ids: list[int] | None = None) -> None:
        self.rate = rate
        self.exempt_ids = set(exempt_ids or [])
        self.redis = redis
        self._local: dict[int, float] = {}

    async def _is_throttled(self, user_id: int) -> bool:
        if self.rate <= 0:
            return False
        if self.redis is not None:
            ok = await self.redis.set(f"throttle:{user_id}", 1, px=int(self.rate * 1000), nx=True)
            return not ok
        now = time.monotonic()
        if now - self._local.get(user_id, 0.0) < self.rate:
            return True
        self._local[user_id] = now
        if len(self._local) > 10_000:
            cutoff = now - self.rate
            self._local = {k: v for k, v in self._local.items() if v >= cutoff}
        return False

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user: TgUser | None = data.get("event_from_user")
        if tg_user is not None and tg_user.id not in self.exempt_ids and await self._is_throttled(tg_user.id):
            if isinstance(event, Update) and event.callback_query:
                await event.callback_query.answer(texts.THROTTLED)
            return None
        return await handler(event, data)
