from aiogram import Bot, F, Router
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.bot.handlers.user.xenmeta_link import link_line, unlink_kb
from app.modules.shop.config import Settings
from app.modules.shop.db.models import User
from app.modules.shop.db.repositories import OrderRepo, UserRepo
from app.modules.shop.services import referral, wallet
from app.modules.shop.utils.formatting import esc, money

router = Router(name="user.account")


@router.message(F.text == texts.BTN_ACCOUNT)
async def account(message: Message, session: AsyncSession, user: User, settings: Settings, bot: Bot) -> None:
    await session.refresh(user)
    referral_text = ""
    percent = await referral.effective_percent(session, settings.referral_percent)
    if percent > 0:
        me = await bot.me()
        referral_text = texts.REFERRAL_INFO.format(
            percent=percent,
            count=await UserRepo(session).count_referrals(user.id),
            link=f"https://t.me/{me.username}?start=ref_{user.id}",
        )
    text = texts.ACCOUNT_INFO.format(
        id=user.id,
        name=esc(user.full_name),
        balance=money(user.balance),
        orders=await OrderRepo(session).count_by_user(user.id),
        referral=referral_text,
    )
    link_text, linked = await link_line(session, user)
    text += link_text
    txs = await wallet.recent_transactions(session, user.id, limit=5)
    if txs:
        text += texts.TX_HISTORY_TITLE
        for tx in txs:
            sign = "+" if tx.amount > 0 else ""
            text += (
                f"• {tx.created_at.strftime('%d/%m %H:%M')} "
                f"{texts.TX_TYPES.get(tx.type.value, tx.type.value)}: {sign}{money(tx.amount)}\n"
            )
    await message.answer(text, reply_markup=unlink_kb() if linked else None)
