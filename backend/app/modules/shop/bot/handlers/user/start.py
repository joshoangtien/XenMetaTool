from aiogram import F, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.bot.callbacks import NavCB
from app.modules.shop.bot.keyboards.user import main_menu
from app.modules.shop.bot.order_flow import local_time
from app.modules.shop.config import Settings
from app.modules.shop.db.models import User
from app.modules.shop.services import referral, xenmeta
from app.modules.shop.services.errors import ServiceError
from app.modules.shop.utils.formatting import esc

router = Router(name="user.start")


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    session: AsyncSession,
    user: User,
    is_new_user: bool,
    settings: Settings,
) -> None:
    await state.clear()
    # Liên kết tài khoản XenMetaTool: t.me/<bot>?start=link_<mã> (mã tạo ở XenMetaTool → Hồ sơ)
    if command.args and command.args.startswith(xenmeta.LINK_PREFIX):
        try:
            account = await xenmeta.consume_link_token(session, user, command.args.removeprefix(xenmeta.LINK_PREFIX))
            await message.answer(texts.LINK_OK.format(email=esc(account.email)))
        except ServiceError as exc:
            await message.answer(f"⚠️ {esc(str(exc))}")
    welcome = None
    # Link giới thiệu: t.me/<bot>?start=ref_<user_id>. Chỉ ghi nhận khi user mới.
    if is_new_user and command.args and command.args.startswith("ref_"):
        ref_raw = command.args.removeprefix("ref_")
        if ref_raw.isdigit() and int(ref_raw) != user.id and await session.get(User, int(ref_raw)):
            user.referrer_id = int(ref_raw)
            welcome = await referral.create_welcome_coupon(session, user, settings.referral_percent)
            await session.commit()

    await message.answer(
        texts.WELCOME.format(name=esc(message.from_user.full_name)),
        reply_markup=main_menu(user.id in settings.admin_ids),
    )
    if welcome is not None:
        await message.answer(
            texts.WELCOME_COUPON.format(
                percent=welcome.percent, code=welcome.code, until=local_time(welcome.expires_at, settings)
            )
        )


@router.message(F.text == texts.BTN_SUPPORT)
async def support(message: Message, settings: Settings) -> None:
    if settings.support_username:
        await message.answer(texts.SUPPORT.format(support="@" + settings.support_username.lstrip("@")))
    else:
        await message.answer(texts.SUPPORT_NONE)


@router.callback_query(NavCB.filter(F.to == "close"))
async def close(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.delete()
    await callback.answer(texts.CANCELLED)
