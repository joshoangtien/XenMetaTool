from aiogram import Dispatcher
from aiogram.fsm.storage.base import BaseStorage
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.shop.bot.handlers import admin, user
from app.modules.shop.bot.handlers.user import fallback
from app.modules.shop.bot.middlewares import (
    DbSessionMiddleware,
    EscapeStateMiddleware,
    ThrottlingMiddleware,
    UserMiddleware,
)
from app.modules.shop.config import Settings
from app.modules.shop.services.notification import Notifier


def build_dispatcher(
    settings: Settings,
    sessionmaker: async_sessionmaker[AsyncSession],
    storage: BaseStorage,
    notifier: Notifier,
    redis: Redis | None = None,
) -> Dispatcher:
    dp = Dispatcher(storage=storage, settings=settings, notifier=notifier, sessionmaker=sessionmaker)

    # Thứ tự: chống spam -> mở DB session -> nạp user
    dp.update.outer_middleware(ThrottlingMiddleware(settings.throttle_rate, redis, exempt_ids=settings.admin_ids))
    dp.update.outer_middleware(DbSessionMiddleware(sessionmaker))
    dp.update.outer_middleware(UserMiddleware(settings.admin_ids))
    dp.message.outer_middleware(EscapeStateMiddleware())

    dp.include_router(admin.get_router(settings.admin_ids))
    dp.include_router(user.get_router())
    dp.include_router(fallback.router)  # luôn đặt cuối
    return dp
