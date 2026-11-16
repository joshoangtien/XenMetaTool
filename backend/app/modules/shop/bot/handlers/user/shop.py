from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.bot.callbacks import BuyCB, CategoryCB, NavCB, ProductCB, QtyCB, QtyStepCB
from app.modules.shop.bot.delivery import deliver
from app.modules.shop.bot.keyboards import user as kb
from app.modules.shop.bot.keyboards.admin import pending_order_actions
from app.modules.shop.bot.states import Checkout
from app.modules.shop.config import Settings
from app.modules.shop.db.models import DeliveryType, OrderStatus, User
from app.modules.shop.db.repositories import CatalogRepo
from app.modules.shop.services import coupon as coupon_service
from app.modules.shop.services import crypto_pay, shop_layout
from app.modules.shop.services import events as events_service
from app.modules.shop.services import order as order_service
from app.modules.shop.services import warranty as warranty_service
from app.modules.shop.services.errors import (
    CouponInvalid,
    InsufficientBalance,
    InvalidQuantity,
    OutOfStock,
    ProductUnavailable,
    ServiceError,
)
from app.modules.shop.services.files_db import remember_file_id
from app.modules.shop.services.notification import Notifier
from app.modules.shop.utils.formatting import esc, money

router = Router(name="user.shop")


# ---------- Danh mục / sản phẩm ----------


async def _render_categories(session: AsyncSession) -> tuple[str, object]:
    repo = CatalogRepo(session)
    pinned = await repo.list_pinned()
    cats = await repo.list_categories()
    loose = [p for p in await repo.list_products(None) if not p.is_pinned]  # đã hiện ở nhóm ghim
    if not (pinned or cats or loose):
        return texts.SHOP_EMPTY, None
    shown = pinned + loose
    stock = await repo.stock_counts([p.id for p in shown])
    sales = await events_service.sale_percents(session)
    sale_for = {p.id: events_service.product_sale(p, sales) for p in shown}
    text = texts.SHOP_TITLE
    if sales[0]:
        text += "\n" + texts.SALE_BANNER.format(percent=sales[0])
    layout = await shop_layout.get_layout(session)
    return text, kb.shop_home(pinned, cats, loose, stock, sale_for, layout)


_icons_rejected = False  # Telegram từ chối icon custom emoji (chủ bot không có Premium) -> lần sau bỏ luôn


def _has_custom_icons(markup) -> bool:
    return markup is not None and any(b.icon_custom_emoji_id for row in markup.inline_keyboard for b in row)


async def send_menu(send, text: str, markup) -> None:
    """Gửi/sửa menu; nếu Telegram không nhận icon logo thì gửi lại bản không icon (khách không thấy lỗi)."""
    global _icons_rejected
    if _icons_rejected:
        markup = kb.strip_icons(markup)
    try:
        await send(text, reply_markup=markup)
    except TelegramBadRequest as exc:
        if not _has_custom_icons(markup) or "message is not modified" in str(exc):
            raise
        logger.warning("Telegram từ chối icon custom emoji ({}) — dùng menu không icon", exc)
        _icons_rejected = True
        await send(text, reply_markup=kb.strip_icons(markup))


@router.message(F.text == texts.BTN_SHOP)
async def shop(message: Message, state: FSMContext, session: AsyncSession) -> None:
    await state.clear()
    text, markup = await _render_categories(session)
    await send_menu(message.answer, text, markup)


@router.callback_query(NavCB.filter(F.to == "shop"))
async def back_to_shop(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    await state.clear()
    text, markup = await _render_categories(session)
    await send_menu(callback.message.edit_text, text, markup)
    await callback.answer()


@router.callback_query(CategoryCB.filter())
async def show_category(
    callback: CallbackQuery, callback_data: CategoryCB, state: FSMContext, session: AsyncSession
) -> None:
    await state.clear()
    repo = CatalogRepo(session)
    category = await repo.get_category(callback_data.id)
    if category is None or not category.is_active:
        await callback.answer(texts.CATEGORY_EMPTY, show_alert=True)
        return
    items = await repo.list_products(category.id)
    stock = await repo.stock_counts([p.id for p in items])
    text = texts.CATEGORY_TITLE.format(name=esc(category.name))
    if not items:
        text += "\n\n" + texts.CATEGORY_EMPTY
    sale = await events_service.sale_percent(session, category.id)
    if sale:
        text += "\n" + texts.SALE_BANNER.format(percent=sale)
    layout = await shop_layout.get_layout(session)
    markup = kb.products(items, stock, sale, show_stock=bool(layout.get("show_stock", True)))
    await send_menu(callback.message.edit_text, text, markup)
    await callback.answer()


@router.callback_query(ProductCB.filter())
async def show_product(
    callback: CallbackQuery, callback_data: ProductCB, state: FSMContext, session: AsyncSession
) -> None:
    await state.clear()
    repo = CatalogRepo(session)
    product = await repo.get_product(callback_data.id)
    if product is None or not product.is_sellable:
        await callback.answer(texts.ERR_PRODUCT_UNAVAILABLE, show_alert=True)
        return
    available = await repo.stock_count(product.id) if product.delivery_type == DeliveryType.STOCK else None
    text = texts.PRODUCT_DETAIL.format(
        name=esc(product.name),
        description=f"{esc(product.description)}\n\n" if product.description else "",
        price=_price_text(product.price, await events_service.sale_percent(session, product.category_id)),
        stock=available
        if available is not None
        else {DeliveryType.DIGITAL: texts.STOCK_DIGITAL, DeliveryType.LICENSE: texts.STOCK_LICENSE}.get(
            product.delivery_type, texts.STOCK_MANUAL
        ),
        warranty=warranty_service.label(product.warranty_unit, product.warranty_value),
        qty_line=_qty_line(product, available),
    )
    await callback.message.edit_text(text, reply_markup=kb.product_qty(product, available))
    await callback.answer()


def _qty_line(product, available: int | None) -> str:
    low, high = kb.qty_bounds(product, available)
    if high < low:
        return "\n" + texts.ERR_OUT_OF_STOCK.format(available=available or 0)
    if high > low:
        return f"🔢 Mua từ {low} đến {high} (chỉnh ở bước thanh toán)\n"
    return ""


def _price_text(price: int, sale: int) -> str:
    if not sale:
        return money(price)
    return f"<s>{money(price)}</s> {money(price - price * sale // 100)} (-{sale}%)"


# ---------- Chọn số lượng & xác nhận ----------


async def _show_confirm(
    target: Message,
    state: FSMContext,
    session: AsyncSession,
    user: User,
    settings: Settings,
    *,
    edit: bool,
) -> None:
    data = await state.get_data()
    auto_coupon = False
    if not data.get("coupon"):
        # Mã cá nhân (vd mã chào mừng từ link giới thiệu) tự áp vào đơn
        personal = await coupon_service.find_personal_coupon(session, user.id)
        if personal is not None:
            await state.update_data(coupon=personal.code)
            data["coupon"] = personal.code
            auto_coupon = True
    q = await order_service.quote(session, user.id, data["product_id"], data["qty"], data.get("coupon"))
    repo = CatalogRepo(session)
    product = await repo.get_product(data["product_id"])
    available = await repo.stock_count(product.id) if product.delivery_type == DeliveryType.STOCK else None
    low, high = kb.qty_bounds(product, available)
    discount_line = ""
    if q.sale_discount:
        discount_line += texts.SALE_LINE.format(percent=q.sale_percent, discount=money(q.sale_discount))
    if q.coupon_discount:
        discount_line += texts.DISCOUNT_LINE.format(code=esc(q.coupon_code), discount=money(q.coupon_discount))
        if auto_coupon:
            discount_line = discount_line.rstrip("\n") + f" — {texts.COUPON_AUTO}\n"
    text = texts.CONFIRM_ORDER.format(
        name=esc(q.product_name),
        qty=q.quantity,
        unit_price=money(q.unit_price),
        discount_line=discount_line,
        total=money(q.total),
        balance=money(user.balance),
    )
    markup = kb.confirm_order(
        can_afford=user.balance >= q.total,
        has_coupon=bool(q.coupon_code),
        qr_enabled=settings.bank_configured and q.total > 0,
        balance=user.balance,
        qty=(q.quantity, low, high),
        binance_enabled=q.total > 0 and crypto_pay.is_ready(settings, await crypto_pay.get_config(session)),
    )
    text += texts.PAY_CHOOSE
    await state.set_state(Checkout.confirming)
    if edit:
        await target.edit_text(text, reply_markup=markup)
    else:
        await target.answer(text, reply_markup=markup)


def _error_text(exc: ServiceError) -> str:
    if isinstance(exc, OutOfStock):
        return texts.ERR_OUT_OF_STOCK.format(available=exc.available)
    if isinstance(exc, InsufficientBalance):
        return texts.ERR_INSUFFICIENT.format(required=money(exc.required), balance=money(exc.balance))
    if isinstance(exc, InvalidQuantity):
        return texts.ERR_QTY.format(min_qty=exc.min_qty, max_qty=exc.max_qty)
    if isinstance(exc, ProductUnavailable):
        return texts.ERR_PRODUCT_UNAVAILABLE
    return f"❌ {esc(exc)}"


@router.callback_query(QtyCB.filter(F.qty > 0))
async def choose_qty(
    callback: CallbackQuery,
    callback_data: QtyCB,
    state: FSMContext,
    session: AsyncSession,
    user: User,
    settings: Settings,
) -> None:
    await state.set_data({"product_id": callback_data.product_id, "qty": callback_data.qty})
    try:
        await _show_confirm(callback.message, state, session, user, settings, edit=True)
    except ServiceError as exc:
        await state.clear()
        await callback.answer(_error_text(exc).replace("<b>", "").replace("</b>", ""), show_alert=True)
        return
    await callback.answer()


@router.callback_query(QtyCB.filter(F.qty == 0))
async def ask_qty(callback: CallbackQuery, callback_data: QtyCB, state: FSMContext, session: AsyncSession) -> None:
    product = await CatalogRepo(session).get_product(callback_data.product_id)
    if product is None or not product.is_active:
        await callback.answer(texts.ERR_PRODUCT_UNAVAILABLE, show_alert=True)
        return
    await state.set_state(Checkout.entering_qty)
    await state.set_data({"product_id": product.id})
    await callback.message.answer(
        texts.ASK_QTY.format(min_qty=product.min_qty, max_qty=product.max_qty), reply_markup=kb.cancel_inline()
    )
    await callback.answer()


@router.message(Checkout.entering_qty, F.text)
async def enter_qty(message: Message, state: FSMContext, session: AsyncSession, user: User, settings: Settings) -> None:
    raw = message.text.strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer(texts.INVALID_NUMBER, reply_markup=kb.cancel_inline())
        return
    await state.update_data(qty=int(raw))
    try:
        await _show_confirm(message, state, session, user, settings, edit=False)
    except ServiceError as exc:
        await message.answer(_error_text(exc), reply_markup=kb.cancel_inline())


@router.callback_query(StateFilter(Checkout.confirming, Checkout.entering_coupon), QtyStepCB.filter())
async def step_qty(
    callback: CallbackQuery,
    callback_data: QtyStepCB,
    state: FSMContext,
    session: AsyncSession,
    user: User,
    settings: Settings,
) -> None:
    data = await state.get_data()
    if "product_id" not in data:
        await callback.answer(texts.ERR_SESSION_EXPIRED, show_alert=True)
        return
    repo = CatalogRepo(session)
    product = await repo.get_product(data["product_id"])
    if product is None:
        await callback.answer(texts.ERR_PRODUCT_UNAVAILABLE, show_alert=True)
        return
    available = await repo.stock_count(product.id) if product.delivery_type == DeliveryType.STOCK else None
    low, high = kb.qty_bounds(product, available)
    new_qty = data["qty"] + callback_data.d
    if not low <= new_qty <= high:
        await callback.answer(f"Số lượng từ {low} đến {high}")
        return
    await state.update_data(qty=new_qty)
    try:
        await _show_confirm(callback.message, state, session, user, settings, edit=True)
    except ServiceError as exc:
        await callback.answer(_error_text(exc).replace("<b>", "").replace("</b>", ""), show_alert=True)
        return
    await callback.answer()


@router.callback_query(StateFilter(Checkout.confirming, Checkout.entering_coupon), BuyCB.filter(F.action == "qty"))
async def ask_qty_on_confirm(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    data = await state.get_data()
    repo = CatalogRepo(session)
    product = await repo.get_product(data.get("product_id", 0))
    if product is None:
        await callback.answer(texts.ERR_SESSION_EXPIRED, show_alert=True)
        return
    available = await repo.stock_count(product.id) if product.delivery_type == DeliveryType.STOCK else None
    low, high = kb.qty_bounds(product, available)
    await state.set_state(Checkout.entering_qty)
    await callback.message.answer(texts.ASK_QTY.format(min_qty=low, max_qty=high), reply_markup=kb.cancel_inline())
    await callback.answer()


@router.callback_query(Checkout.confirming, BuyCB.filter(F.action == "coupon"))
async def ask_coupon(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Checkout.entering_coupon)
    await callback.message.answer(texts.ASK_COUPON, reply_markup=kb.cancel_inline())
    await callback.answer()


@router.message(Checkout.entering_coupon, F.text)
async def enter_coupon(
    message: Message, state: FSMContext, session: AsyncSession, user: User, settings: Settings
) -> None:
    code = message.text.strip().upper()[:32]
    data = await state.get_data()
    try:
        await order_service.quote(session, user.id, data["product_id"], data["qty"], code)
    except CouponInvalid as exc:
        await message.answer(f"❌ {esc(exc)}", reply_markup=kb.cancel_inline())
        return
    except ServiceError as exc:
        await state.clear()
        await message.answer(_error_text(exc))
        return
    await state.update_data(coupon=code)
    await message.answer(texts.COUPON_APPLIED)
    await _show_confirm(message, state, session, user, settings, edit=False)


@router.callback_query(BuyCB.filter(F.action == "cancel"))
async def cancel_checkout(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(texts.CANCELLED)
    await callback.answer()


@router.callback_query(StateFilter(Checkout.confirming, Checkout.entering_coupon), BuyCB.filter(F.action == "confirm"))
async def confirm_purchase(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
    bot: Bot,
    settings: Settings,
    notifier: Notifier,
) -> None:
    data = await state.get_data()
    if "product_id" not in data or "qty" not in data:
        await state.clear()
        await callback.answer(texts.ERR_SESSION_EXPIRED, show_alert=True)
        return
    # Thiếu tiền: báo ngay, giữ nguyên màn hình để khách chọn Thanh toán QR
    try:
        q = await order_service.quote(session, user.id, data["product_id"], data["qty"], data.get("coupon"))
    except ServiceError:
        q = None
    await session.refresh(user)
    if q is not None and user.balance < q.total:
        await callback.answer(
            texts.ERR_WALLET_SHORT.format(
                balance=money(user.balance), total=money(q.total), short=money(q.total - user.balance)
            ),
            show_alert=True,
        )
        return
    await state.clear()

    # Bỏ nút ngay để tránh bấm 2 lần
    await callback.message.edit_reply_markup(reply_markup=None)
    try:
        result = await order_service.purchase(
            session,
            user.id,
            data["product_id"],
            data["qty"],
            data.get("coupon"),
            referral_default=settings.referral_percent,
        )
    except ServiceError as exc:
        await callback.message.answer(_error_text(exc))
        await callback.answer()
        return

    order = result.order
    await session.refresh(user)
    if order.status == OrderStatus.COMPLETED:
        await callback.message.edit_text(
            texts.ORDER_SUCCESS.format(
                code=order.code,
                name=esc(order.product_name),
                qty=order.quantity,
                total=money(order.total),
                balance=money(user.balance),
            )
        )
        new_file_id = await deliver(
            bot, user.id, order.code, [i.content for i in result.items], result.product, settings, order_id=order.id
        )
        await remember_file_id(session, result.product, new_file_id)
    else:
        await callback.message.edit_text(
            texts.ORDER_PENDING.format(
                code=order.code, name=esc(order.product_name), qty=order.quantity, total=money(order.total)
            )
        )
        await notifier.to_admins(
            f"🆕 Đơn giao tay <code>{order.code}</code>\n"
            f"User: <code>{user.id}</code> @{esc(user.username or '-')}\n"
            f"{esc(order.product_name)} × {order.quantity} — {money(order.total)}",
            reply_markup=pending_order_actions(order.id),
        )
    await callback.answer()
    logger.info("Order {} by {}: {} x{} = {}", order.code, user.id, order.product_name, order.quantity, order.total)
    if result.referral:
        await notifier.to_user(result.referral[0], texts.REFERRAL_BONUS.format(amount=money(result.referral[1])))

    if result.remaining_stock is not None and result.remaining_stock <= settings.low_stock_threshold:
        await notifier.to_admins(
            f"⚠️ Sắp hết hàng: <b>{esc(order.product_name)}</b> còn <b>{result.remaining_stock}</b>"
        )
