import asyncio

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.types import InlineKeyboardMarkup
from loguru import logger


class Notifier:
    def __init__(self, bot: Bot, admin_ids: list[int]) -> None:
        self.bot = bot
        self.admin_ids = admin_ids

    async def to_user(self, user_id: int, text: str, reply_markup: InlineKeyboardMarkup | None = None) -> bool:
        for _ in range(3):
            try:
                await self.bot.send_message(user_id, text, reply_markup=reply_markup)
                return True
            except TelegramRetryAfter as exc:
                await asyncio.sleep(exc.retry_after)
            except TelegramAPIError as exc:
                logger.debug("Không gửi được tin cho {}: {}", user_id, exc)
                return False
        return False

    async def to_admins(self, text: str, reply_markup: InlineKeyboardMarkup | None = None) -> None:
        for admin_id in self.admin_ids:
            await self.to_user(admin_id, text, reply_markup)
