"""Nạp ví và thanh toán đơn bằng USDT qua Binance Pay (tài khoản cá nhân, khớp theo số tiền/ghi chú)."""

import time

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.shop.bot import texts
from app.modules.shop.bot.callbacks import BinanceCB, BuyCB
from app.modules.shop.bot.crypto_flow import poll_once
from app.modules.shop.bot.handlers.user.shop import _error_text
from app.modules.shop.bot.keyboards import user as kb
from app.modules.shop.bot.order_flow import local_time
from app.modules.shop.bot.states import Checkout, TopUp
from app.modules.shop.config import Settings
from app.modules.shop.db.models import CryptoInvoice, Order, User
from app.modules.shop.services import crypto_pay
from app.modules.shop.services import order as order_service
from app.modules.shop.services.errors import ServiceError
from app.modules.shop.services.notification import Notifier
from app.modules.shop.utils.formatting import esc, money

router = Router(name="user.binance_pay")
_last_check: dict[int, float] = {}
_CHECK_COOLDOWN = 10  # giây giữa 2 lần bấm "Tôi đã chuyển" của 1 người


async def ready_config(session: AsyncSession, settings: Settings) -> dict | None:
    cfg = await crypto_pay.get_config(session)
    return cfg if crypto_pay.is_ready(settings, cfg) else None


def invoice_text(invoice: CryptoInvoice, cfg: dict, settings: Settings, order: Order | None = None) -> str:
    usdt = crypto_pay.fmt_usdt(invoice.usdt_cents)
    if order is not None:
        title = texts.BINANCE_TITLE_ORDER.format(
            code=order.code, name=esc(order.product_name), qty=order.quantity, total=money(order.total)
        )
    else:
        title = texts.BINANCE_TITLE_TOPUP.format(vnd=money(invoice.amount_vnd), usdt=usdt, rate=money(invoice.rate))
    minutes = max(1, round((invoice.expires_at.timestamp() - time.time()) / 60))
    return texts.BINANCE_INVOICE.format(
        title=title,
        pay_id=esc(cfg["pay_id"]),
        usdt=usdt,
        code=invoice.code,
        deadline=local_time(invoice.expires_at, settings),
        minutes=minutes,
    )


async def send_order_invoice(message: Message, session: AsyncSession, order: Order, settings: Settings) -> bool:
    cfg = await ready_config(session, settings)
    if cfg is None:
        return False
    invoice = await crypto_pay.invoice_for_order(session, order, cfg)
    await message.answer(
        invoice_text(invoice, cfg, settings, order), reply_markup=kb.binance_order_invoice(invoice.id, order.id)
    )
    return True


# ---------------- nạp ví ----------------


@router.callback_query(BinanceCB.filter(F.action == "menu"))
async def topup_menu(callback: CallbackQuery, session: AsyncSession, settings: Settings) -> None:
    cfg = await ready_config(session, settings)
    if cfg is None:
        await callback.answer(texts.BINANCE_UNAVAILABLE, show_alert=True)
        return
    await callback.message.answer(
        texts.BINANCE_TOPUP_CHOOSE.format(rate=money(cfg["rate"]), min=crypto_pay.fmt_usdt(crypto_pay.MIN_TOPUP_CENTS)),
        reply_markup=kb.binance_amounts(),
    )
    await callback.answer()


async def _create_topup(message: Message, session: AsyncSession, user: User, cents: int, settings: Settings) -> None:
    cfg = await ready_config(session, settings)
    if cfg is None:
        await message.answer(texts.BINANCE_UNAVAILABLE)
        return
    try:
        invoice = await crypto_pay.create_topup_invoice(session, user.id, cents, cfg, settings.order_hold_minutes)
    except ServiceError as exc:
        await message.answer(f"❌ {esc(str(exc))}")
        return
    await message.answer(invoice_text(invoice, cfg, settings), reply_markup=kb.binance_topup_invoice(invoice.id))


@router.callback_query(BinanceCB.filter(F.action == "amt"))
async def topup_amount(
    callback: CallbackQuery,
    callback_data: BinanceCB,
    state: FSMContext,
    session: AsyncSession,
    user: User,
    settings: Settings,
) -> None:
    await callback.answer()
    if callback_data.v > 0:
        await _create_topup(callback.message, session, user, callback_data.v, settings)
        return
    await state.set_state(TopUp.entering_usdt)
    await callback.message.answer(
        texts.BINANCE_ASK_AMOUNT.format(min=crypto_pay.fmt_usdt(crypto_pay.MIN_TOPUP_CENTS)),
        reply_markup=kb.cancel_inline(),
    )


@router.message(TopUp.entering_usdt, F.text)
async def topup_custom(
    message: Message, state: FSMContext, session: AsyncSession, user: User, settings: Settings
) -> None:
    cents = crypto_pay.parse_usdt(message.text)
    if cents is None or not crypto_pay.MIN_TOPUP_CENTS <= cents <= crypto_pay.MAX_TOPUP_CENTS:
        await message.answer(
            texts.BINANCE_BAD_AMOUNT.format(
                min=crypto_pay.fmt_usdt(crypto_pay.MIN_TOPUP_CENTS), max=crypto_pay.fmt_usdt(crypto_pay.MAX_TOPUP_CENTS)
            ),
            reply_markup=kb.cancel_inline(),
        )
        return
    await state.clear()
    await _create_topup(message, session, user, cents, settings)


@router.callback_query(BinanceCB.filter(F.action == "cancel"))
async def cancel(callback: CallbackQuery, callback_data: BinanceCB, session: AsyncSession, user: User) -> None:
    ok = await crypto_pay.cancel_invoice(session, callback_data.v, user.id)
    await callback.answer()
    if ok:
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(texts.BINANCE_CANCELLED)


@router.callback_query(BinanceCB.filter(F.action == "check"))
async def check(
    callback: CallbackQuery,
    callback_data: BinanceCB,
    session: AsyncSession,
    user: User,
    settings: Settings,
    notifier: Notifier,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    invoice = await session.get(CryptoInvoice, callback_data.v)
    if invoice is None or invoice.user_id != user.id:
        await callback.answer()
        return
    if invoice.status == "paid":
        await callback.answer("✅ Đã nhận tiền cho hóa đơn này", show_alert=True)
        return
    now = time.monotonic()
    if now - _last_check.get(user.id, 0) >= _CHECK_COOLDOWN:
        _last_check[user.id] = now
        await poll_once(sessionmaker, settings, notifier)  # tự báo khách nếu vừa khớp
        await session.refresh(invoice)
    if invoice.status == "paid":
        await callback.answer("✅ Đã nhận tiền", show_alert=False)
        await callback.message.edit_reply_markup(reply_markup=None)
        return
    await callback.answer(texts.BINANCE_CHECKING.format(seconds=settings.binance_poll_seconds), show_alert=True)


# ---------------- thanh toán đơn ----------------


@router.callback_query(StateFilter(Checkout.confirming, Checkout.entering_coupon), BuyCB.filter(F.action == "bnb"))
async def pay_order(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, settings: Settings
) -> None:
    data = await state.get_data()
    await state.clear()
    cfg = await ready_config(session, settings)
    if "product_id" not in data or "qty" not in data or cfg is None:
        await callback.answer(texts.ERR_SESSION_EXPIRED if cfg else texts.BINANCE_UNAVAILABLE, show_alert=True)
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
    await send_order_invoice(callback.message, session, result.order, settings)
