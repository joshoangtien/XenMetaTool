"""Tài nguyên của module shop bên trong backend FastAPI (khác container bot chạy polling).

Backend cần: cấu hình shop (bot.env), engine async trên database chung, khóa mã hóa kho, và một `Bot` aiogram
CHỈ để gửi tin (giao hàng, báo khách, broadcast) — không polling, nên chạy nhiều bản backend vẫn an toàn.
Thiếu cấu hình (chưa có BOT_TOKEN / STOCK_ENCRYPTION_KEY) thì module vẫn nạp, API shop trả 503.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.errors import AppError
from app.modules.shop.config import Settings
from app.modules.shop.db.session import create_engine, create_sessionmaker
from app.modules.shop.services.notification import Notifier
from app.modules.shop.utils.crypto import init_cipher

log = logging.getLogger("app.shop")


@dataclass
class ShopRuntime:
    settings: Settings
    engine: AsyncEngine
    sessionmaker: async_sessionmaker[AsyncSession]
    notifier: Notifier

    def session(self) -> AsyncSession:
        return self.sessionmaker()


_runtime: ShopRuntime | None = None
_error: str | None = None


def build(settings: Settings, notifier: Notifier | None = None, *, init_crypto: bool = True) -> ShopRuntime:
    if init_crypto:
        init_cipher(settings.stock_encryption_key.get_secret_value())
    engine = create_engine(settings.database_url)
    if notifier is None:
        bot = Bot(settings.bot_token.get_secret_value(), default=DefaultBotProperties(parse_mode=ParseMode.HTML))
        notifier = Notifier(bot, settings.admin_ids)
    return ShopRuntime(settings, engine, create_sessionmaker(engine), notifier)


async def startup() -> None:
    global _runtime, _error
    if _runtime is not None:
        return
    try:
        _runtime = build(Settings())
        _error = None
    except (ValidationError, ValueError) as exc:  # thiếu/sai bot.env: backend vẫn chạy, API shop báo 503
        _error = str(exc).splitlines()[0]
        log.warning("Module shop chưa cấu hình (%s) — API shop trả 503", _error)


async def shutdown() -> None:
    global _runtime
    rt, _runtime = _runtime, None
    if rt is None:
        return
    await rt.engine.dispose()
    bot = getattr(rt.notifier, "bot", None)
    if bot is not None and hasattr(bot, "session"):
        await bot.session.close()


def install(rt: ShopRuntime | None) -> None:
    """Thay runtime (test)."""
    global _runtime
    _runtime = rt


def get_runtime() -> ShopRuntime:
    if _runtime is None:
        raise AppError(
            503, "Shop chưa được cấu hình (thiếu BOT_TOKEN / STOCK_ENCRYPTION_KEY trong bot.env)", "shop.unconfigured"
        )
    return _runtime
