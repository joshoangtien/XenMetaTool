"""Khách gửi yêu cầu bảo hành cho đơn còn hạn."""

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.bot.callbacks import WarrantyCB
from app.modules.shop.bot.keyboards import user as kb
from app.modules.shop.bot.states import WarrantyClaimForm
from app.modules.shop.db.models import User
from app.modules.shop.db.repositories import OrderRepo
from app.modules.shop.services import warranty as warranty_service
from app.modules.shop.services.errors import ServiceError
from app.modules.shop.services.notification import Notifier
from app.modules.shop.utils.formatting import esc, money

router = Router(name="user.warranty")


@router.callback_query(WarrantyCB.filter())
async def start_claim(
    callback: CallbackQuery, callback_data: WarrantyCB, state: FSMContext, session: AsyncSession, user: User
) -> None:
    order = await OrderRepo(session).get(callback_data.order_id)
    if order is None or order.user_id != user.id:
        await callback.answer(texts.ORDER_NOT_FOUND, show_alert=True)
        return
    st = warranty_service.state(order)
    if not st.active:
        await callback.answer("Đơn không còn trong thời hạn bảo hành", show_alert=True)
        return
    if await warranty_service.open_claim_for(session, order.id):
        await callback.answer("Đơn này đang có yêu cầu bảo hành chờ xử lý", show_alert=True)
        return
    await state.set_state(WarrantyClaimForm.reason)
    await state.set_data({"order_id": order.id})
    await callback.message.answer(texts.WARRANTY_ASK.format(code=order.code), reply_markup=kb.cancel_inline())
    await callback.answer()


@router.message(WarrantyClaimForm.reason, F.text | F.photo)
async def submit_claim(
    message: Message, state: FSMContext, session: AsyncSession, user: User, notifier: Notifier
) -> None:
    reason = (message.text or message.caption or "").strip()
    photo = message.photo[-1].file_id if message.photo else None
    if not reason and not photo:
        await message.answer(texts.WARRANTY_NEED_TEXT, reply_markup=kb.cancel_inline())
        return
    data = await state.get_data()
    await state.clear()
    try:
        claim = await warranty_service.create_claim(
            session, data["order_id"], user.id, reason or "(chỉ gửi ảnh)", photo
        )
    except ServiceError as exc:
        await message.answer(f"❌ {esc(exc)}")
        return
    order = await OrderRepo(session).get(claim.order_id)
    await message.answer(texts.WARRANTY_SENT.format(id=claim.id, code=order.code))

    admin_text = (
        f"🛡 <b>Yêu cầu bảo hành #{claim.id}</b>\n"
        f"Đơn <code>{order.code}</code> · {esc(order.product_name)} × {order.quantity} · {money(order.total)}\n"
        f"User: <code>{user.id}</code> @{esc(user.username or '-')}\n\n"
        f"{esc(claim.reason)}\n\n"
        "Xử lý: trang quản trị web → 🛡 Bảo hành (/web)"
    )
    for admin_id in notifier.admin_ids:
        try:
            if photo:
                await notifier.bot.send_photo(admin_id, photo, caption=admin_text[:1000])
            else:
                await notifier.bot.send_message(admin_id, admin_text)
        except Exception:  # noqa: BLE001
            await notifier.to_user(admin_id, admin_text)
