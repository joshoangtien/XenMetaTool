"""Liên kết tài khoản XenMetaTool và kích hoạt key nâng cấp đã mua ngay trong bot."""

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.bot.callbacks import LicenseCB
from app.modules.shop.bot.order_flow import local_time
from app.modules.shop.config import Settings
from app.modules.shop.db.models import OrderStatus, User
from app.modules.shop.db.repositories import OrderRepo
from app.modules.shop.services import xenmeta
from app.modules.shop.services.errors import ServiceError
from app.modules.shop.utils.formatting import esc

router = Router(name="user.xenmeta")


def unlink_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=texts.BTN_UNLINK, callback_data=LicenseCB(action="unlink"))
    return kb.as_markup()


async def link_line(session: AsyncSession, user: User) -> tuple[str, bool]:
    """Dòng trạng thái liên kết cho màn Tài khoản: (text, đã liên kết?)."""
    account = await xenmeta.xenmeta_account(session, user.xenmeta_user_id)
    if account is None:
        return texts.LINK_NONE, False
    return texts.LINK_INFO.format(email=esc(account.email), plan=account.plan), True


@router.callback_query(LicenseCB.filter(F.action == "act"))
async def activate(
    callback: CallbackQuery, callback_data: LicenseCB, session: AsyncSession, user: User, settings: Settings
) -> None:
    order = await OrderRepo(session).get(callback_data.id)
    if order is None or order.user_id != user.id or order.status != OrderStatus.COMPLETED:
        await callback.answer(texts.ORDER_NOT_FOUND, show_alert=True)
        return
    await session.refresh(user)
    account = await xenmeta.xenmeta_account(session, user.xenmeta_user_id)
    if account is None:
        await callback.answer()
        await callback.message.answer(texts.LICENSE_NOT_LINKED)
        return
    pending = [(key, display) for key, display, done in await xenmeta.order_keys(session, order.id) if not done]
    if not pending:
        await callback.answer(texts.LICENSE_ALL_USED, show_alert=True)
        return
    key, display = pending[0]
    try:
        result = await xenmeta.redeem_for(session, account.user_id, key)
    except ServiceError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    until = (
        texts.LICENSE_LIFETIME
        if result.expires_at is None
        else texts.LICENSE_UNTIL.format(date=local_time(result.expires_at, settings))
    )
    await callback.answer()
    await callback.message.answer(
        texts.LICENSE_ACTIVATED.format(key=display, email=esc(result.email), plan=result.plan.capitalize(), until=until)
    )
    if len(pending) == 1:  # hết key để kích hoạt: bỏ nút
        await callback.message.edit_reply_markup(reply_markup=None)


@router.callback_query(LicenseCB.filter(F.action == "unlink"))
async def unlink(callback: CallbackQuery, session: AsyncSession, user: User) -> None:
    await xenmeta.unlink(session, customer_id=user.id)
    await callback.answer(texts.UNLINK_OK, show_alert=True)
    await callback.message.edit_reply_markup(reply_markup=None)
