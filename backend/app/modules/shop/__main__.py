import asyncio
import sys

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError, TelegramServerError, TelegramUnauthorizedError
from aiogram.fsm.storage.base import BaseStorage
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import BotCommand, BotCommandScopeChat
from aiohttp import web
from loguru import logger
from redis.asyncio import Redis

from app.modules.shop.bot.crypto_flow import poll_loop as binance_poll_loop
from app.modules.shop.bot.order_flow import expiry_loop
from app.modules.shop.bot.setup import build_dispatcher
from app.modules.shop.config import get_settings
from app.modules.shop.db.session import create_engine, create_sessionmaker
from app.modules.shop.services.notification import Notifier
from app.modules.shop.utils.crypto import init_cipher


def health_app() -> web.Application:
    async def health(_request: web.Request) -> web.Response:
        return web.json_response({"ok": True})

    app = web.Application()
    app.router.add_get("/health", health)
    return app


async def _connect_telegram(bot: Bot) -> None:
    """Chờ tới khi gọi được Telegram. /health vẫn trả lời trong lúc chờ."""
    delay = 5
    while True:
        try:
            await bot.delete_webhook(drop_pending_updates=False)
            me = await bot.me()
            logger.info("Kết nối Telegram OK: @{}", me.username)
            return
        except TelegramUnauthorizedError:
            logger.error("BOT_TOKEN không hợp lệ — kiểm tra lại bot.env.")
            delay = 300
        except (TelegramNetworkError, TelegramServerError) as exc:
            logger.warning("Chưa kết nối được Telegram ({}). Thử lại sau {}s", exc, delay)
        await asyncio.sleep(delay)
        delay = min(delay * 2, 300)


async def _set_commands(bot: Bot, admin_ids: list[int]) -> None:
    try:
        await bot.set_my_commands([BotCommand(command="start", description="Mở menu chính")])
    except Exception as exc:  # noqa: BLE001
        logger.warning("Không set được lệnh bot: {}", exc)
    admin_cmds = [
        BotCommand(command="start", description="Mở menu chính"),
        BotCommand(command="admin", description="Bảng quản trị"),
        BotCommand(command="web", description="Link trang quản trị web"),
        BotCommand(command="emoji", description="Lấy ID custom emoji làm icon"),
        BotCommand(command="stats", description="Thống kê"),
        BotCommand(command="user", description="Xem user"),
        BotCommand(command="addbal", description="Cộng/trừ số dư"),
        BotCommand(command="order", description="Xem đơn"),
        BotCommand(command="refund", description="Hoàn tiền đơn"),
        BotCommand(command="coupon", description="Tạo mã giảm giá"),
    ]
    for admin_id in admin_ids:
        try:
            await bot.set_my_commands(admin_cmds, scope=BotCommandScopeChat(chat_id=admin_id))
        except Exception as exc:  # noqa: BLE001 — admin chưa /start bot
            logger.warning("Không set được lệnh cho admin {}: {}", admin_id, exc)


async def main() -> None:
    settings = get_settings()
    logger.remove()
    logger.add(sys.stderr, level=settings.log_level)

    init_cipher(settings.stock_encryption_key.get_secret_value())
    engine = create_engine(settings.database_url)
    sessionmaker = create_sessionmaker(engine)

    redis: Redis | None = Redis.from_url(settings.redis_url) if settings.redis_url else None
    storage: BaseStorage = RedisStorage(redis) if redis else MemoryStorage()

    bot = Bot(settings.bot_token.get_secret_value(), default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    notifier = Notifier(bot, settings.admin_ids)
    dp = build_dispatcher(settings, sessionmaker, storage, notifier, redis)

    # Trang quản trị, blog và webhook thanh toán do backend XenMetaTool phục vụ;
    # container bot chỉ còn polling + các vòng lặp nền, /health cho healthcheck.
    runner = web.AppRunner(health_app(), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, settings.web_host, settings.web_port).start()
    logger.info("Healthcheck tại {}:{}/health", settings.web_host, settings.web_port)

    expiry_task = asyncio.create_task(expiry_loop(sessionmaker, notifier))
    # Binance Pay: tự bỏ qua khi chưa có API key hoặc chưa bật trong XenMetaTool
    binance_task = asyncio.create_task(binance_poll_loop(sessionmaker, settings, notifier))
    try:
        await _connect_telegram(bot)
        await _set_commands(bot, settings.admin_ids)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        expiry_task.cancel()
        binance_task.cancel()
        await runner.cleanup()
        await bot.session.close()
        await storage.close()  # RedisStorage tự đóng luôn kết nối Redis
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
