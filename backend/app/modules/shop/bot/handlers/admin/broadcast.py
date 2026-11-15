import asyncio
import contextlib

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot.callbacks import AdminCB
from app.modules.shop.bot.keyboards import admin as kb
from app.modules.shop.bot.states import AdminBroadcast
from app.modules.shop.db.repositories import UserRepo

router = Router(name="admin.broadcast")

_SEND_DELAY = 0.05  # ~20 tin/giây, dưới giới hạn 30/s của Telegram
_running: set[asyncio.Task] = set()


@router.callback_query(AdminCB.filter((F.section == "bc") & (F.action == "")))
async def broadcast_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminBroadcast.waiting_message)
    await callback.message.answer(
        "📣 Gửi tin nhắn cần thông báo (text, ảnh, video... đều được). Tin sẽ được copy y nguyên tới mọi user.",
        reply_markup=kb.cancel(),
    )
    await callback.answer()


@router.message(AdminBroadcast.waiting_message)
async def broadcast_preview(message: Message, state: FSMContext) -> None:
    await state.set_state(AdminBroadcast.confirming)
    await state.set_data({"chat_id": message.chat.id, "message_id": message.message_id})
    await message.answer("👆 Xem trước ở trên. Gửi cho toàn bộ user?", reply_markup=kb.broadcast_confirm())


@router.callback_query(AdminBroadcast.confirming, AdminCB.filter((F.section == "bc") & (F.action == "cancel")))
async def broadcast_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("Đã hủy gửi thông báo.")
    await callback.answer()


async def _run_broadcast(bot: Bot, user_ids: list[int], from_chat: int, message_id: int, admin_id: int) -> None:
    sent = failed = 0
    for uid in user_ids:
        for _ in range(3):
            try:
                await bot.copy_message(uid, from_chat, message_id)
                sent += 1
                break
            except TelegramRetryAfter as exc:
                await asyncio.sleep(exc.retry_after)
            except TelegramAPIError:
                failed += 1
                break
        await asyncio.sleep(_SEND_DELAY)
    logger.info("Broadcast done: sent={} failed={}", sent, failed)
    with contextlib.suppress(TelegramAPIError):
        await bot.send_message(admin_id, f"📣 Gửi xong: ✅ {sent} | ❌ {failed}")


@router.callback_query(AdminBroadcast.confirming, AdminCB.filter((F.section == "bc") & (F.action == "send")))
async def broadcast_send(callback: CallbackQuery, state: FSMContext, session: AsyncSession, bot: Bot) -> None:
    data = await state.get_data()
    await state.clear()
    user_ids = [uid async for uid in UserRepo(session).iter_active_ids()]
    await callback.message.edit_text(f"⏳ Đang gửi cho {len(user_ids)} user...")
    await callback.answer()
    task = asyncio.create_task(
        _run_broadcast(bot, user_ids, data["chat_id"], data["message_id"], callback.from_user.id)
    )
    _running.add(task)
    task.add_done_callback(_running.discard)
