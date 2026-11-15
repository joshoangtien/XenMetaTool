from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.bot.callbacks import TopUpCB
from app.modules.shop.bot.delivery import send_bank_qr
from app.modules.shop.bot.handlers.user.binance_pay import ready_config
from app.modules.shop.bot.keyboards import user as kb
from app.modules.shop.bot.states import TopUp
from app.modules.shop.config import Settings
from app.modules.shop.db.models import User
from app.modules.shop.services import crypto_pay
from app.modules.shop.services.payment.vietqr import topup_memo
from app.modules.shop.utils.formatting import esc, money, parse_amount

router = Router(name="user.topup")


def _support(settings: Settings) -> str:
    return "@" + settings.support_username.lstrip("@") if settings.support_username else "admin"


async def _send_bank_info(message: Message, user: User, amount: int, settings: Settings) -> None:
    memo = topup_memo(settings.topup_prefix, user.id)
    caption = texts.TOPUP_INFO.format(
        amount=money(amount),
        account_no=esc(settings.bank_account_no),
        account_name=esc(settings.bank_account_name or ""),
        memo=memo,
    )
    await send_bank_qr(message, settings, amount, memo, caption)


@router.message(F.text == texts.BTN_TOPUP)
async def topup_menu(message: Message, state: FSMContext, session: AsyncSession, settings: Settings) -> None:
    await state.clear()
    binance_cfg = await ready_config(session, settings)
    if not settings.bank_configured:
        if binance_cfg is not None:  # chỉ có Binance Pay: vào thẳng menu USDT
            await message.answer(
                texts.BINANCE_TOPUP_CHOOSE.format(
                    rate=money(binance_cfg["rate"]), min=crypto_pay.fmt_usdt(crypto_pay.MIN_TOPUP_CENTS)
                ),
                reply_markup=kb.binance_amounts(),
            )
            return
        await message.answer(texts.TOPUP_DISABLED.format(support=_support(settings)))
        return
    await message.answer(
        texts.TOPUP_CHOOSE.format(min=money(settings.topup_min_amount)),
        reply_markup=kb.topup_amounts(binance=binance_cfg is not None),
    )


@router.callback_query(TopUpCB.filter(F.amount > 0))
async def topup_preset(callback: CallbackQuery, callback_data: TopUpCB, user: User, settings: Settings) -> None:
    if not settings.bank_configured:
        await callback.answer(texts.TOPUP_DISABLED.format(support=_support(settings)), show_alert=True)
        return
    await _send_bank_info(callback.message, user, callback_data.amount, settings)
    await callback.answer()


@router.callback_query(TopUpCB.filter(F.amount == 0))
async def topup_custom(callback: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    if not settings.bank_configured:
        await callback.answer(texts.TOPUP_DISABLED.format(support=_support(settings)), show_alert=True)
        return
    await state.set_state(TopUp.entering_amount)
    await callback.message.answer(
        texts.TOPUP_ASK_AMOUNT.format(min=money(settings.topup_min_amount)), reply_markup=kb.cancel_inline()
    )
    await callback.answer()


@router.message(TopUp.entering_amount, F.text)
async def topup_amount(message: Message, state: FSMContext, user: User, settings: Settings) -> None:
    amount = parse_amount(message.text)
    if amount is None:
        await message.answer(texts.INVALID_NUMBER, reply_markup=kb.cancel_inline())
        return
    if amount < settings.topup_min_amount:
        await message.answer(
            texts.TOPUP_MIN.format(min=money(settings.topup_min_amount)), reply_markup=kb.cancel_inline()
        )
        return
    await state.clear()
    await _send_bank_info(message, user, amount, settings)
