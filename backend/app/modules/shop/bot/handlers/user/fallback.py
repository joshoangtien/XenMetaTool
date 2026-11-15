from aiogram import Router
from aiogram.types import CallbackQuery, Message

from app.modules.shop.bot import texts
from app.modules.shop.bot.keyboards.user import main_menu
from app.modules.shop.config import Settings

router = Router(name="user.fallback")


@router.message()
async def unknown_message(message: Message, settings: Settings) -> None:
    await message.answer(texts.UNKNOWN, reply_markup=main_menu(message.from_user.id in settings.admin_ids))


@router.callback_query()
async def stale_callback(callback: CallbackQuery) -> None:
    await callback.answer(texts.ERR_SESSION_EXPIRED, show_alert=True)
