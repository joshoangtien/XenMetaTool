"""Thanh toán từng đơn bằng chuyển khoản QR: giữ hàng, chờ tiền về, tự giao."""

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.bot.callbacks import BuyCB, OrderPayCB
from app.modules.shop.bot.delivery import send_bank_qr
from app.modules.shop.bot.handlers.user.shop import _error_text
from app.modules.shop.bot.keyboards import user as kb
from app.modules.shop.bot.order_flow import announce_paid_order, local_time
from app.modules.shop.bot.states import Checkout
from app.modules.shop.config import Settings
from app.modules.shop.db.models import Order, OrderStatus, User
from app.modules.shop.db.repositories import OrderRepo
from app.modules.shop.services import crypto_pay
from app.modules.shop.services import order as order_service
from app.modules.shop.services.errors import InsufficientBalance, ServiceError
from app.modules.shop.services.files_db import remember_file_id
from app.modules.shop.services.notification import Notifier
from app.modules.shop.utils.formatting import esc, money

router = Router(name="user.qr_pay")


async def send_qr(message: Message, order: Order, settings: Settings) -> None:
    caption = texts.QR_ORDER.format(
        code=order.code,
        name=esc(order.product_name),
        qty=order.quantity,
        total=money(order.total),
        account_no=esc(settings.bank_account_no or ""),
        account_name=esc(settings.bank_account_name or ""),
        deadline=local_time(order.expires_at, settings),
        minutes=settings.order_hold_minutes,
    )
    await send_bank_qr(message, settings, order.total, order.code, caption, kb.awaiting_order(order.id))


@router.callback_query(StateFilter(Checkout.confirming, Checkout.entering_coupon), BuyCB.filter(F.action == "qr"))
async def pay_by_qr(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, settings: Settings
) -> None:
    data = await state.get_data()
    await state.clear()
    if "product_id" not in data or "qty" not in data or not settings.bank_configured:
        await callback.answer(texts.ERR_SESSION_EXPIRED, show_alert=True)
        return
    await callback.message.edit_reply_markup(reply_markup=None)
    try:
        result = await order_service.create_awaiting_order(
            session,
            user.id,
            data["product_id"],
            data["qty"],
            data.get("coupon"),
            hold_minutes=settings.order_hold_minutes,
        )
    except ServiceError as exc:
        await callback.message.answer(_error_text(exc))
        await callback.answer()
        return
    await callback.answer()
    await send_qr(callback.message, result.order, settings)


async def _own_order(session: AsyncSession, order_id: int, user: User) -> Order | None:
    order = await OrderRepo(session).get(order_id)
    return order if order is not None and order.user_id == user.id else None


@router.callback_query(OrderPayCB.filter(F.action == "qr"))
async def show_qr_again(
    callback: CallbackQuery, callback_data: OrderPayCB, session: AsyncSession, user: User, settings: Settings
) -> None:
    order = await _own_order(session, callback_data.id, user)
    if order is None or order.status != OrderStatus.AWAITING_PAYMENT:
        await callback.answer("Đơn không còn chờ thanh toán", show_alert=True)
        return
    # Đơn đang trả bằng Binance Pay (hoặc shop chỉ nhận USDT): hiện lại hóa đơn USDT
    from app.modules.shop.bot.handlers.user.binance_pay import send_order_invoice

    has_invoice = await crypto_pay.latest_for_order(session, order.id) is not None
    if (has_invoice or not settings.bank_configured) and await send_order_invoice(
        callback.message, session, order, settings
    ):
        await callback.answer()
        return
    if not settings.bank_configured:
        await callback.answer("Đơn không còn chờ thanh toán", show_alert=True)
        return
    await callback.answer()
    await send_qr(callback.message, order, settings)


@router.callback_query(OrderPayCB.filter(F.action == "wallet"))
async def pay_with_wallet(
    callback: CallbackQuery,
    callback_data: OrderPayCB,
    session: AsyncSession,
    user: User,
    settings: Settings,
    notifier: Notifier,
) -> None:
    try:
        result = await order_service.pay_awaiting_with_wallet(
            session, callback_data.id, user.id, referral_default=settings.referral_percent
        )
    except InsufficientBalance as exc:
        await callback.answer(
            f"Số dư {money(exc.balance)} chưa đủ {money(exc.required)}. Chuyển khoản theo QR hoặc nạp thêm.",
            show_alert=True,
        )
        return
    except ServiceError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    await session.refresh(user)
    new_file_id = await announce_paid_order(
        notifier,
        settings,
        result.order,
        result.items,
        balance=user.balance,
        remaining_stock=result.remaining_stock,
        username=user.username,
        product=result.product,
    )
    await remember_file_id(session, result.product, new_file_id)
    if result.referral:
        await notifier.to_user(result.referral[0], texts.REFERRAL_BONUS.format(amount=money(result.referral[1])))


@router.callback_query(OrderPayCB.filter(F.action == "cancel"))
async def cancel_awaiting(
    callback: CallbackQuery, callback_data: OrderPayCB, session: AsyncSession, user: User
) -> None:
    try:
        order = await order_service.cancel_awaiting_by_user(session, callback_data.id, user.id)
    except ServiceError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(texts.QR_CANCELLED.format(code=order.code))
