import asyncio

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.bot.callbacks import GameCB
from app.modules.shop.config import Settings
from app.modules.shop.db.models import User
from app.modules.shop.services import game
from app.modules.shop.services.errors import InsufficientBalance, ServiceError
from app.modules.shop.utils.formatting import esc, money

router = Router(name="user.game")
_FRAMES = ("🍒", "💎", "🍀", "🔔", "⭐️")


def _spin_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=texts.GAME_SPIN_BTN, callback_data=GameCB(action="spin"))
    return kb.as_markup()


@router.message(F.text == texts.BTN_GAME)
async def game_menu(message: Message, session: AsyncSession, user: User, settings: Settings) -> None:
    config = await game.get_config(session)
    prizes = await game.list_prizes(session, active_only=True)
    if not config["enabled"] or not prizes:
        await message.answer(texts.GAME_CLOSED)
        return
    used = await game.spins_today(session, user.id, settings.tz)
    total_weight = sum(p.weight for p in prizes)
    prize_lines = "\n".join(
        f"• {esc(p.label)}" + (f" — {money(p.amount)}" if p.amount else "") + f" ({p.weight * 100 / total_weight:.1f}%)"
        for p in prizes
    )
    await message.answer(
        texts.GAME_INTRO.format(
            left=max(0, config["spins_per_day"] - used),
            per_day=config["spins_per_day"],
            cost=money(config["cost"]) if config["cost"] else "Miễn phí",
            prizes=prize_lines,
        ),
        reply_markup=_spin_kb(),
    )


@router.callback_query(GameCB.filter(F.action == "spin"))
async def game_spin(callback: CallbackQuery, session: AsyncSession, user: User, settings: Settings) -> None:
    try:
        result = await game.spin(session, user.id, settings.tz)
    except InsufficientBalance as exc:
        await callback.answer(f"Số dư không đủ, cần {money(exc.required)}", show_alert=True)
        return
    except ServiceError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer()

    msg = await callback.message.answer(f"{texts.GAME_SPINNING} {_FRAMES[0]}")
    for frame in _FRAMES[1:]:
        await asyncio.sleep(0.4)
        await msg.edit_text(f"{texts.GAME_SPINNING} {frame}")

    template = texts.GAME_WIN if result.amount > 0 else texts.GAME_LOSE
    await msg.edit_text(
        template.format(
            label=esc(result.prize_label),
            amount=money(result.amount),
            balance=money(result.balance_after),
            left=result.spins_left,
        ),
        reply_markup=_spin_kb() if result.spins_left > 0 else None,
    )
