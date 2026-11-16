import math

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.bot.callbacks import OrderCB, OrdersPageCB
from app.modules.shop.bot.delivery import deliver
from app.modules.shop.bot.keyboards import user as kb
from app.modules.shop.bot.order_flow import local_time
from app.modules.shop.config import Settings
from app.modules.shop.db.models import ClaimStatus, OrderStatus, User
from app.modules.shop.db.repositories import CatalogRepo, OrderRepo
from app.modules.shop.services import order as order_service
from app.modules.shop.services import warranty as warranty_service
from app.modules.shop.services.files_db import remember_file_id
from app.modules.shop.utils.formatting import esc, money

router = Router(name="user.orders")
PAGE_SIZE = 8


async def _render(session: AsyncSession, user_id: int, page: int):
    repo = OrderRepo(session)
    total = await repo.count_by_user(user_id)
    if total == 0:
        return texts.ORDERS_EMPTY, None
    pages = max(1, math.ceil(total / PAGE_SIZE))
    page = min(max(1, page), pages)
    orders = await repo.list_by_user(user_id, offset=(page - 1) * PAGE_SIZE, limit=PAGE_SIZE)
    return texts.ORDERS_TITLE.format(page=page, pages=pages), kb.orders_list(orders, page, pages)


@router.message(F.text == texts.BTN_ORDERS)
async def my_orders(message: Message, session: AsyncSession, user: User) -> None:
    text, markup = await _render(session, user.id, 1)
    await message.answer(text, reply_markup=markup)


@router.callback_query(OrdersPageCB.filter())
async def orders_page(callback: CallbackQuery, callback_data: OrdersPageCB, session: AsyncSession, user: User) -> None:
    text, markup = await _render(session, user.id, callback_data.page)
    await callback.message.edit_text(text, reply_markup=markup)
    await callback.answer()


def warranty_lines(order, claims, settings: Settings) -> tuple[str, bool]:
    """Dòng mô tả bảo hành của đơn + có được gửi yêu cầu không."""
    st = warranty_service.state(order)
    if not st.has_warranty:
        line = texts.WARRANTY_NONE
    elif order.status != OrderStatus.COMPLETED:
        line = texts.WARRANTY_NOT_STARTED.format(label=st.label)
    elif st.lifetime:
        line = texts.WARRANTY_LIFETIME
    elif st.active:
        line = texts.WARRANTY_ACTIVE.format(label=st.label, until=local_time(st.until, settings))
    else:
        line = texts.WARRANTY_EXPIRED.format(label=st.label)
    for c in claims[:3]:
        line += "\n" + texts.CLAIM_LINE.format(id=c.id, status=texts.CLAIM_STATUS.get(c.status.value, c.status.value))
    has_open = any(c.status == ClaimStatus.OPEN for c in claims)
    return line, st.active and not has_open


@router.callback_query(OrderCB.filter(F.action == "view"))
async def order_detail(
    callback: CallbackQuery, callback_data: OrderCB, session: AsyncSession, user: User, settings: Settings
) -> None:
    order = await OrderRepo(session).get(callback_data.id)
    if order is None or order.user_id != user.id:
        await callback.answer(texts.ORDER_NOT_FOUND, show_alert=True)
        return
    text = texts.ORDER_DETAIL.format(
        code=order.code,
        name=esc(order.product_name),
        qty=order.quantity,
        total=money(order.total),
        status=texts.ORDER_STATUS.get(order.status.value, order.status.value),
        created=order.created_at.strftime("%d/%m/%Y %H:%M"),
    )
    if order.status == OrderStatus.CANCELLED and order.note:
        text += f"\nLý do: {esc(order.note)}"
    claims = await warranty_service.claims_of_order(session, order.id)
    wline, can_claim = warranty_lines(order, claims, settings)
    text += "\n\n" + wline
    await callback.message.edit_text(
        text,
        reply_markup=kb.order_detail(order, can_download=order.status == OrderStatus.COMPLETED, can_claim=can_claim),
    )
    await callback.answer()


@router.callback_query(OrderCB.filter(F.action == "download"))
async def order_download(
    callback: CallbackQuery, callback_data: OrderCB, session: AsyncSession, user: User, bot: Bot, settings: Settings
) -> None:
    order = await OrderRepo(session).get(callback_data.id)
    if order is None or order.user_id != user.id or order.status != OrderStatus.COMPLETED:
        await callback.answer(texts.ORDER_NOT_FOUND, show_alert=True)
        return
    contents = await order_service.delivered_contents(session, order)
    product = await CatalogRepo(session).get_product(order.product_id) if order.product_id else None
    await callback.answer()
    # Nội dung số/gửi kèm luôn lấy bản mới nhất của sản phẩm (tool cập nhật thì khách tải lại là có)
    new_file_id = await deliver(bot, user.id, order.code, contents, product, settings, order_id=order.id)
    await remember_file_id(session, product, new_file_id)
