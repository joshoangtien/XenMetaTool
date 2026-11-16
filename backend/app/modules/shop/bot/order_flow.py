"""Thông báo & giao hàng dùng chung cho bot, webhook thanh toán và web admin."""

import asyncio
from datetime import UTC, datetime

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.shop.bot import texts
from app.modules.shop.bot.delivery import deliver
from app.modules.shop.bot.keyboards.admin import pending_order_actions
from app.modules.shop.config import Settings
from app.modules.shop.db.models import Order, OrderStatus, Product, StockItem
from app.modules.shop.services import order as order_service
from app.modules.shop.services.notification import Notifier
from app.modules.shop.services.payment.processing import ProcessResult, ProcessStatus
from app.modules.shop.utils.formatting import esc, money


def cancel_notice(order: Order, refunded: int, reason: str) -> str:
    text = f"❌ Đơn <code>{order.code}</code> đã bị hủy."
    if refunded:
        text += f" Đã hoàn <b>{money(refunded)}</b> vào số dư."
    return text + f"\nLý do: {esc(reason)}"


def local_time(dt: datetime, settings: Settings) -> str:
    dt = dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    return dt.astimezone(settings.tz).strftime("%H:%M %d/%m")


async def announce_paid_order(
    notifier: Notifier,
    settings: Settings,
    order: Order,
    items: list[StockItem],
    *,
    balance: int | None,
    remaining_stock: int | None,
    username: str | None = None,
    product: Product | None = None,
) -> str | None:
    """Báo khách + giao hàng (kho / nội dung số) hoặc báo admin (giao tay) sau khi đơn đã thanh toán.
    Trả về file_id Telegram mới (nếu vừa upload file) để caller lưu DB."""
    new_file_id = None
    if order.status == OrderStatus.COMPLETED:
        await notifier.to_user(
            order.user_id,
            texts.ORDER_SUCCESS.format(
                code=order.code,
                name=esc(order.product_name),
                qty=order.quantity,
                total=money(order.total),
                balance=money(balance or 0),
            ),
        )
        try:
            new_file_id = await deliver(
                notifier.bot,
                order.user_id,
                order.code,
                [i.content for i in items],
                product,
                settings,
                order_id=order.id,
            )
        except Exception as exc:  # noqa: BLE001 — khách vẫn tải lại được trong mục Đơn hàng
            logger.warning("Không gửi được hàng đơn {} cho {}: {}", order.code, order.user_id, exc)
    else:
        await notifier.to_user(
            order.user_id,
            texts.ORDER_PENDING.format(
                code=order.code, name=esc(order.product_name), qty=order.quantity, total=money(order.total)
            ),
        )
        await notifier.to_admins(
            f"🆕 Đơn giao tay <code>{order.code}</code>\n"
            f"User: <code>{order.user_id}</code> @{esc(username or '-')}\n"
            f"{esc(order.product_name)} × {order.quantity} — {money(order.total)}",
            reply_markup=pending_order_actions(order.id),
        )
    logger.info(
        "Order {} paid by {}: {} x{} = {}", order.code, order.user_id, order.product_name, order.quantity, order.total
    )
    if remaining_stock is not None and remaining_stock <= settings.low_stock_threshold:
        await notifier.to_admins(f"⚠️ Sắp hết hàng: <b>{esc(order.product_name)}</b> còn <b>{remaining_stock}</b>")
    return new_file_id


async def notify_payment_result(notifier: Notifier, settings: Settings, result: ProcessResult) -> None:
    """Sau khi webhook ghi nhận tiền về."""
    from app.modules.shop.bot.notify import notify_credit, notify_unmatched

    if result.status == ProcessStatus.UNMATCHED:
        await notify_unmatched(notifier, result)
        return
    if result.status != ProcessStatus.CREDITED or result.payment is None:
        return
    order = result.order
    if order is None:
        await notify_credit(notifier, result)
        return

    amount = money(result.payment.amount)
    if result.order_paid:
        await notifier.to_user(order.user_id, texts.QR_RECEIVED.format(amount=amount, code=order.code))
        await announce_paid_order(
            notifier,
            settings,
            order,
            result.items,
            balance=result.balance_after,
            remaining_stock=result.remaining_stock,
            product=result.product,
        )
    elif result.order_short:
        await notifier.to_user(
            order.user_id,
            texts.QR_SHORT.format(amount=amount, code=order.code, short=money(result.order_short)),
        )
    else:
        await notifier.to_user(
            order.user_id,
            texts.QR_LATE.format(amount=amount, code=order.code, balance=money(result.balance_after or 0)),
        )
    if result.referrer_id and result.referral_bonus:
        await notifier.to_user(result.referrer_id, texts.REFERRAL_BONUS.format(amount=money(result.referral_bonus)))


async def expire_once(sessionmaker: async_sessionmaker[AsyncSession], notifier: Notifier) -> int:
    async with sessionmaker() as session:
        expired = await order_service.expire_orders(session)
    for order in expired:
        await notifier.to_user(order.user_id, texts.QR_EXPIRED.format(code=order.code))
    if expired:
        logger.info("Hết hạn {} đơn chờ chuyển khoản", len(expired))
    return len(expired)


async def expiry_loop(sessionmaker: async_sessionmaker[AsyncSession], notifier: Notifier, interval: int = 60) -> None:
    """Chạy nền: trả hàng của đơn chờ chuyển khoản quá hạn về kho."""
    while True:
        try:
            await expire_once(sessionmaker, notifier)
        except Exception:  # noqa: BLE001
            logger.exception("Lỗi khi dọn đơn hết hạn")
        await asyncio.sleep(interval)
