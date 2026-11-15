from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Update
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.db.models import User

_SEEN_UPDATE_INTERVAL = timedelta(minutes=5)


class UserMiddleware(BaseMiddleware):
    """Tạo/cập nhật user trong DB, chặn user bị ban. Đặt `data["user"]`."""

    def __init__(self, admin_ids: list[int]) -> None:
        self.admin_ids = set(admin_ids)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user: TgUser | None = data.get("event_from_user")
        session: AsyncSession = data["session"]
        if tg_user is None or tg_user.is_bot:
            return await handler(event, data)

        now = datetime.now(UTC)
        user = await session.get(User, tg_user.id)
        if user is None:
            user = User(id=tg_user.id, username=tg_user.username, full_name=tg_user.full_name, last_seen_at=now)
            session.add(user)
            data["is_new_user"] = True
            await session.commit()
        else:
            data["is_new_user"] = False
            last_seen = user.last_seen_at if user.last_seen_at.tzinfo else user.last_seen_at.replace(tzinfo=UTC)
            if (
                user.username != tg_user.username
                or user.full_name != tg_user.full_name
                or now - last_seen > _SEEN_UPDATE_INTERVAL
            ):
                user.username = tg_user.username
                user.full_name = tg_user.full_name
                user.last_seen_at = now
                await session.commit()

        if user.is_banned and tg_user.id not in self.admin_ids:
            if isinstance(event, Update):
                if event.callback_query:
                    await event.callback_query.answer(texts.BANNED, show_alert=True)
                elif event.message:
                    await event.message.answer(texts.BANNED)
            return None

        data["user"] = user
        return await handler(event, data)
