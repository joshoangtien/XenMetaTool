"""📅 Điểm danh và 🤝 Giới thiệu bạn bè."""

from urllib.parse import quote

from aiogram import Bot, F, Router
from aiogram.types import Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.config import Settings
from app.modules.shop.db.models import User
from app.modules.shop.services import checkin, referral
from app.modules.shop.services.errors import ServiceError
from app.modules.shop.utils.formatting import esc, money

router = Router(name="user.rewards")


@router.message(F.text == texts.BTN_CHECKIN)
async def do_checkin(message: Message, session: AsyncSession, user: User, settings: Settings) -> None:
    cfg = await checkin.get_config(session)
    if not cfg["enabled"]:
        await message.answer(texts.CHECKIN_OFF)
        return
    st = await checkin.status(session, user.id, settings.tz)
    if st.checked_today:
        await message.answer(texts.CHECKIN_DONE.format(streak=st.streak, next_reward=money(st.next_reward)))
        return
    try:
        res = await checkin.check_in(session, user.id, settings.tz)
    except ServiceError as exc:
        await message.answer(f"📅 {esc(exc)}")
        return
    await message.answer(
        texts.CHECKIN_OK.format(
            amount=money(res.amount), streak=res.streak, balance=money(res.balance), next_reward=money(res.next_reward)
        )
    )


def referral_link(bot_username: str, user_id: int) -> str:
    return f"https://t.me/{bot_username}?start=ref_{user_id}"


@router.message(F.text == texts.BTN_REFER)
async def refer(message: Message, session: AsyncSession, user: User, settings: Settings, bot: Bot) -> None:
    cfg = await referral.get_config(session, settings.referral_percent)
    percent = int(cfg["percent"]) if cfg["enabled"] else 0
    if percent <= 0:
        await message.answer(texts.REFER_OFF)
        return
    me = await bot.me()
    link = referral_link(me.username, user.id)
    count, earned = await referral.stats(session, user.id)
    kb = InlineKeyboardBuilder()
    kb.button(
        text=texts.BTN_SHARE,
        url=f"https://t.me/share/url?url={quote(link, safe='')}&text={quote(texts.REFER_SHARE_TEXT)}",
    )
    rule = (texts.REFER_RULE_TOPUP if cfg["basis"] == "topup" else texts.REFER_RULE_PURCHASE).format(percent=percent)
    if int(cfg["window_days"]):
        rule += texts.REFER_WINDOW.format(days=cfg["window_days"])
    if int(cfg["min_amount"]):
        rule += texts.REFER_MIN.format(min=money(int(cfg["min_amount"])))
    rule += "."
    welcome = texts.REFER_WELCOME.format(percent=cfg["welcome_percent"]) if int(cfg["welcome_percent"]) else ""
    await message.answer(
        texts.REFER_INFO.format(rule=rule, welcome=welcome, link=link, count=count, earned=money(earned)),
        reply_markup=kb.as_markup(),
        disable_web_page_preview=True,
    )
