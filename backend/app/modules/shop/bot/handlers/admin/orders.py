from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.bot.callbacks import AdminCB
from app.modules.shop.bot.delivery import send_items
from app.modules.shop.bot.keyboards import admin as kb
from app.modules.shop.bot.order_flow import cancel_notice
from app.modules.shop.bot.states import AdminDeliver
from app.modules.shop.config import Settings
from app.modules.shop.db.models import Order, OrderStatus
from app.modules.shop.db.repositories import OrderRepo
from app.modules.shop.services import order as order_service
from app.modules.shop.services.errors import ServiceError
from app.modules.shop.services.notification import Notifier
from app.modules.shop.utils.formatting import esc, money

router = Router(name="admin.orders")


def order_text(o: Order) -> str:
    return (
        f"🧾 <b>Đơn {o.code}</b>\n\n"
        f"User: <code>{o.user_id}</code>\n"
        f"Sản phẩm: {esc(o.product_name)} × {o.quantity}\n"
        f"Đơn giá: {money(o.unit_price)}"
        + (f" | Giảm: {money(o.discount)} ({esc(o.coupon_code)})" if o.discount else "")
        + f"\nTổng: <b>{money(o.total)}</b>\n"
        f"Trạng thái: {texts.ORDER_STATUS.get(o.status.value, o.status.value)}\n"
        f"Tạo lúc: {o.created_at.strftime('%d/%m/%Y %H:%M')}"
        + (f"\nGhi chú: {esc(o.note)}" if o.note and o.status == OrderStatus.CANCELLED else "")
    )


@router.callback_query(AdminCB.filter(F.section == "pending"))
async def pending_list(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    await state.clear()
    orders = await OrderRepo(session).list_pending()
    text = f"🕐 <b>Đơn chờ giao</b>: {len(orders)}" if orders else "Không có đơn nào đang chờ."
    await callback.message.edit_text(text, reply_markup=kb.pending_orders(orders))
    await callback.answer()


@router.callback_query(AdminCB.filter((F.section == "order") & (F.action == "")))
async def order_view(callback: CallbackQuery, callback_data: AdminCB, session: AsyncSession) -> None:
    order = await OrderRepo(session).get(callback_data.id)
    if order is None:
        await callback.answer("Không tìm thấy đơn", show_alert=True)
        return
    markup = kb.pending_order_actions(order.id) if order.status == OrderStatus.PENDING else None
    await callback.message.answer(order_text(order), reply_markup=markup)
    await callback.answer()


@router.callback_query(AdminCB.filter((F.section == "order") & (F.action == "deliver")))
async def order_deliver(
    callback: CallbackQuery, callback_data: AdminCB, state: FSMContext, session: AsyncSession
) -> None:
    order = await OrderRepo(session).get(callback_data.id)
    if order is None or order.status != OrderStatus.PENDING:
        await callback.answer("Đơn không còn ở trạng thái chờ", show_alert=True)
        return
    await state.set_state(AdminDeliver.waiting_content)
    await state.set_data({"order_id": order.id})
    await callback.message.answer(
        f"📤 Gửi nội dung giao cho đơn <code>{order.code}</code> (text, mỗi dòng 1 item):", reply_markup=kb.cancel()
    )
    await callback.answer()


@router.message(AdminDeliver.waiting_content, F.text)
async def order_deliver_content(
    message: Message, state: FSMContext, session: AsyncSession, bot: Bot, settings: Settings, notifier: Notifier
) -> None:
    data = await state.get_data()
    await state.clear()
    try:
        order = await order_service.complete_manual_order(session, data["order_id"], message.text.strip())
    except ServiceError as exc:
        await message.answer(f"❌ {esc(exc)}")
        return
    await notifier.to_user(order.user_id, f"✅ Đơn <code>{order.code}</code> đã được giao!")
    contents = await order_service.delivered_contents(session, order)
    try:
        await send_items(bot, order.user_id, order.code, contents, settings.delivery_inline_limit)
        await message.answer(f"✅ Đã giao đơn <code>{order.code}</code>.")
    except Exception as exc:  # noqa: BLE001
        await message.answer(
            f"⚠️ Đơn đã hoàn thành nhưng không gửi được cho user ({esc(exc)}).\nUser có thể tải lại trong mục Đơn hàng."
        )


@router.callback_query(AdminCB.filter((F.section == "order") & (F.action == "cancel")))
async def order_cancel_ask(callback: CallbackQuery, callback_data: AdminCB, session: AsyncSession) -> None:
    order = await OrderRepo(session).get(callback_data.id)
    if order is None or order.status == OrderStatus.CANCELLED:
        await callback.answer("Đơn không tồn tại hoặc đã hủy", show_alert=True)
        return
    await callback.message.edit_text(
        order_text(order)
        + (
            "\n\nHủy đơn chờ thanh toán (nhả hàng về kho)?"
            if order.status == OrderStatus.AWAITING_PAYMENT
            else f"\n\nHủy và hoàn <b>{money(order.total)}</b> cho user?"
        ),
        reply_markup=kb.confirm("order", order.id, "cancel_yes", "pending"),
    )
    await callback.answer()


async def _cancel_and_notify(
    session: AsyncSession, notifier: Notifier, order_id: int, reason: str
) -> order_service.CancelResult:
    result = await order_service.cancel_order(session, order_id, reason)
    await notifier.to_user(result.order.user_id, cancel_notice(result.order, result.refunded, reason))
    return result


@router.callback_query(AdminCB.filter((F.section == "order") & (F.action == "cancel_yes")))
async def order_cancel_yes(
    callback: CallbackQuery, callback_data: AdminCB, session: AsyncSession, notifier: Notifier
) -> None:
    try:
        result = await _cancel_and_notify(session, notifier, callback_data.id, "Admin hủy đơn")
    except ServiceError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.message.edit_text(
        f"✅ Đã hủy đơn <code>{result.order.code}</code>"
        + (f" và hoàn {money(result.refunded)}." if result.refunded else " (chưa thanh toán, đã nhả hàng).")
    )
    await callback.answer()


@router.message(Command("order"))
async def cmd_order(message: Message, command: CommandObject, session: AsyncSession) -> None:
    if not command.args:
        await message.answer("Cú pháp: /order &lt;mã đơn&gt;")
        return
    order = await OrderRepo(session).get_by_code(command.args.strip())
    if order is None:
        await message.answer("Không tìm thấy đơn")
        return
    markup = kb.pending_order_actions(order.id) if order.status == OrderStatus.PENDING else None
    await message.answer(order_text(order), reply_markup=markup)


@router.message(Command("refund"))
async def cmd_refund(message: Message, command: CommandObject, session: AsyncSession, notifier: Notifier) -> None:
    parts = (command.args or "").split(maxsplit=1)
    if not parts:
        await message.answer("Cú pháp: /refund &lt;mã đơn&gt; [lý do]")
        return
    order = await OrderRepo(session).get_by_code(parts[0])
    if order is None:
        await message.answer("Không tìm thấy đơn")
        return
    reason = parts[1] if len(parts) > 1 else "Admin hoàn tiền"
    try:
        result = await _cancel_and_notify(session, notifier, order.id, reason)
    except ServiceError as exc:
        await message.answer(f"❌ {esc(exc)}")
        return
    await message.answer(f"✅ Đã hủy đơn <code>{order.code}</code>, hoàn {money(result.refunded)}.")
