import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from loguru import logger
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import (
    Coupon,
    CouponUsage,
    DeliveryType,
    Order,
    OrderStatus,
    Product,
    StockItem,
    StockStatus,
    TransactionType,
)
from app.modules.shop.db.repositories import CatalogRepo, OrderRepo, UserRepo
from app.modules.shop.services import coupon as coupon_service
from app.modules.shop.services import events as events_service
from app.modules.shop.services import referral as referral_service
from app.modules.shop.services import wallet, warranty, xenmeta
from app.modules.shop.services.errors import (
    InsufficientBalance,
    InvalidQuantity,
    OrderStateError,
    OutOfStock,
    ProductUnavailable,
    UserNotFound,
)
from app.modules.shop.utils.formatting import random_code


@dataclass
class Quote:
    product_id: int
    product_name: str
    quantity: int
    unit_price: int
    subtotal: int
    discount: int
    total: int
    coupon_code: str | None = None
    sale_percent: int = 0
    sale_discount: int = 0
    coupon_discount: int = 0


@dataclass
class PurchaseResult:
    order: Order
    items: list[StockItem] = field(default_factory=list)
    remaining_stock: int | None = None
    product: Product | None = None  # để giao nội dung cố định / nội dung gửi kèm
    referral: tuple[int, int] | None = None  # (người giới thiệu, hoa hồng) nếu đơn này có trả hoa hồng


async def _reward_referrer(session: AsyncSession, order_id: int, referral_default: int) -> tuple[int, int] | None:
    """Trả hoa hồng sau khi đơn đã commit — lỗi ở đây không được làm hỏng đơn hàng."""
    try:
        return await referral_service.reward_order(session, order_id, referral_default)
    except Exception:  # noqa: BLE001
        logger.exception("Không trả được hoa hồng giới thiệu cho đơn {}", order_id)
        return None


async def _validated_product(session: AsyncSession, product_id: int, quantity: int):
    product = await CatalogRepo(session).get_product(product_id)
    if product is None or not product.is_sellable:
        raise ProductUnavailable("Sản phẩm không còn bán")
    if product.delivery_type == DeliveryType.DIGITAL:
        if quantity != 1:
            raise InvalidQuantity(1, 1)
    elif not product.min_qty <= quantity <= product.max_qty:
        raise InvalidQuantity(product.min_qty, product.max_qty)
    return product


_OWNED_STATUSES = (OrderStatus.AWAITING_PAYMENT, OrderStatus.PENDING, OrderStatus.COMPLETED)


async def _check_once_per_user(session: AsyncSession, product: Product, user_id: int) -> None:
    if not product.once_per_user:
        return
    stmt = select(Order.id).where(
        Order.user_id == user_id, Order.product_id == product.id, Order.status.in_(_OWNED_STATUSES)
    )
    if (await session.execute(stmt.limit(1))).first() is not None:
        raise OrderStateError("Bạn đã mua sản phẩm này rồi — xem lại trong 📦 Đơn hàng")


async def _price(session: AsyncSession, product, quantity: int, coupon) -> Quote:
    """Giá = đơn giá × SL, trừ flash sale (nếu có), rồi trừ mã giảm giá trên phần còn lại."""
    subtotal = product.price * quantity
    sale_pct = await events_service.sale_percent(session, product.category_id)
    sale_discount = subtotal * sale_pct // 100
    coupon_discount = coupon_service.calc_discount(subtotal - sale_discount, coupon.percent) if coupon else 0
    discount = sale_discount + coupon_discount
    return Quote(
        product_id=product.id,
        product_name=product.name,
        quantity=quantity,
        unit_price=product.price,
        subtotal=subtotal,
        discount=discount,
        total=subtotal - discount,
        coupon_code=coupon.code if coupon else None,
        sale_percent=sale_pct,
        sale_discount=sale_discount,
        coupon_discount=coupon_discount,
    )


async def quote(
    session: AsyncSession, user_id: int, product_id: int, quantity: int, coupon_code: str | None = None
) -> Quote:
    """Tính giá (chưa khóa gì). Dùng cho màn hình xác nhận."""
    product = await _validated_product(session, product_id, quantity)
    await _check_once_per_user(session, product, user_id)
    coupon = await coupon_service.get_valid_coupon(session, coupon_code, user_id) if coupon_code else None
    return await _price(session, product, quantity, coupon)


async def purchase(
    session: AsyncSession,
    user_id: int,
    product_id: int,
    quantity: int,
    coupon_code: str | None = None,
    *,
    referral_default: int = 0,
) -> PurchaseResult:
    """Mua hàng bằng số dư — toàn bộ trong MỘT transaction, commit khi thành công, rollback khi lỗi.

    Thứ tự khóa cố định: coupon -> stock -> user, để tránh deadlock.
    """
    catalog = CatalogRepo(session)
    try:
        product = await _validated_product(session, product_id, quantity)
        await _check_once_per_user(session, product, user_id)
        coupon = None
        if coupon_code:
            coupon = await coupon_service.get_valid_coupon(session, coupon_code, user_id, for_update=True)
        price = await _price(session, product, quantity, coupon)
        discount, total = price.discount, price.total

        items: list[StockItem] = []
        if product.delivery_type == DeliveryType.STOCK:
            items = await catalog.lock_available_stock(product.id, quantity)
            if len(items) < quantity:
                raise OutOfStock(available=len(items))

        user = await UserRepo(session).get(user_id, for_update=True)
        if user is None:
            raise UserNotFound(f"User {user_id} không tồn tại")
        if user.balance < total:
            raise InsufficientBalance(balance=user.balance, required=total)

        now = datetime.now(UTC)
        is_auto = product.delivery_type in (DeliveryType.STOCK, DeliveryType.DIGITAL, DeliveryType.LICENSE)
        order = Order(
            code=random_code("DH"),
            user_id=user_id,
            product_id=product.id,
            product_name=product.name,
            quantity=quantity,
            unit_price=product.price,
            discount=discount,
            total=total,
            coupon_code=coupon.code if coupon else None,
            status=OrderStatus.COMPLETED if is_auto else OrderStatus.PENDING,
            completed_at=now if is_auto else None,
        )
        warranty.snapshot(order, product)
        if is_auto:
            warranty.activate(order, now)
        session.add(order)
        await session.flush()
        if product.delivery_type == DeliveryType.LICENSE:
            items = await xenmeta.issue_keys(session, product, order, quantity)

        if total > 0:
            await wallet.change_balance(
                session, user_id, -total, TransactionType.PURCHASE, ref=f"order:{order.id}", note=order.code
            )

        for item in items:
            item.status = StockStatus.SOLD
            item.order_id = order.id
            item.sold_at = now

        if coupon is not None:
            coupon.used_count += 1
            session.add(CouponUsage(coupon_id=coupon.id, user_id=user_id, order_id=order.id))

        await session.flush()
        remaining = await catalog.stock_count(product.id) if product.delivery_type == DeliveryType.STOCK else None
        await session.commit()
    except Exception:
        await session.rollback()
        raise

    result = PurchaseResult(order=order, items=items, remaining_stock=remaining, product=product)
    result.referral = await _reward_referrer(session, order.id, referral_default)
    return result


@dataclass
class CancelResult:
    order: Order
    refunded: int  # 0 nếu đơn chưa thanh toán (chỉ nhả hàng)


async def _lock_order(session: AsyncSession, order_id: int) -> Order | None:
    stmt = select(Order).where(Order.id == order_id).with_for_update().execution_options(populate_existing=True)
    return (await session.execute(stmt)).scalar_one_or_none()


async def _release_reservation(session: AsyncSession, order: Order) -> None:
    """Trả hàng đang giữ về kho và hoàn lượt dùng mã giảm giá của đơn chưa thanh toán."""
    await session.execute(
        update(StockItem)
        .where(StockItem.order_id == order.id, StockItem.status == StockStatus.RESERVED)
        .values(status=StockStatus.AVAILABLE, order_id=None)
    )
    if order.coupon_code:
        usage = (
            await session.execute(select(CouponUsage).where(CouponUsage.order_id == order.id))
        ).scalar_one_or_none()
        if usage is not None:
            coupon = await session.get(Coupon, usage.coupon_id, with_for_update=True)
            if coupon is not None and coupon.used_count > 0:
                coupon.used_count -= 1
            await session.delete(usage)


async def cancel_order(session: AsyncSession, order_id: int, reason: str | None = None) -> CancelResult:
    """Hủy đơn. Đơn đã thanh toán: hoàn tiền vào ví (hàng đã giao KHÔNG trả lại kho).
    Đơn chờ chuyển khoản: chỉ nhả hàng đang giữ, không hoàn gì."""
    try:
        order = await _lock_order(session, order_id)
        if order is None:
            raise OrderStateError("Không tìm thấy đơn")
        if order.status in (OrderStatus.CANCELLED, OrderStatus.EXPIRED):
            raise OrderStateError("Đơn đã bị hủy/hết hạn trước đó")
        refunded = 0
        if order.status == OrderStatus.AWAITING_PAYMENT:
            await _release_reservation(session, order)
        elif order.total > 0:
            await wallet.change_balance(
                session, order.user_id, order.total, TransactionType.REFUND, ref=f"order:{order.id}", note=reason
            )
            refunded = order.total
            await referral_service.clawback_order(session, order.id)
        product = await CatalogRepo(session).get_product(order.product_id) if order.product_id else None
        if product is not None and product.delivery_type == DeliveryType.LICENSE:
            await xenmeta.revoke_order_keys(session, order.id)
        order.status = OrderStatus.CANCELLED
        order.note = reason
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return CancelResult(order, refunded)


# ---------------- Thanh toán từng đơn bằng chuyển khoản ----------------

ORDER_CODE_RE = re.compile(r"DH[A-Z0-9]{8}")
#: Cho thêm thời gian sau hạn hiển thị vì chuyển khoản ngân hàng có thể về chậm
EXPIRY_GRACE = timedelta(minutes=5)


async def create_awaiting_order(
    session: AsyncSession,
    user_id: int,
    product_id: int,
    quantity: int,
    coupon_code: str | None = None,
    *,
    hold_minutes: int = 15,
) -> PurchaseResult:
    """Tạo đơn chờ chuyển khoản: giữ hàng `hold_minutes` phút, chưa trừ tiền."""
    catalog = CatalogRepo(session)
    try:
        product = await _validated_product(session, product_id, quantity)
        if await UserRepo(session).get(user_id) is None:
            raise UserNotFound(f"User {user_id} không tồn tại")
        await _check_once_per_user(session, product, user_id)
        coupon = None
        if coupon_code:
            coupon = await coupon_service.get_valid_coupon(session, coupon_code, user_id, for_update=True)
        price = await _price(session, product, quantity, coupon)
        if price.total <= 0:
            raise OrderStateError("Đơn 0đ — hãy chọn thanh toán bằng số dư")

        items: list[StockItem] = []
        if product.delivery_type == DeliveryType.STOCK:
            items = await catalog.lock_available_stock(product.id, quantity)
            if len(items) < quantity:
                raise OutOfStock(available=len(items))

        order = Order(
            code=await _unique_code(session),
            user_id=user_id,
            product_id=product.id,
            product_name=product.name,
            quantity=quantity,
            unit_price=product.price,
            discount=price.discount,
            total=price.total,
            coupon_code=coupon.code if coupon else None,
            status=OrderStatus.AWAITING_PAYMENT,
            expires_at=datetime.now(UTC) + timedelta(minutes=hold_minutes),
        )
        warranty.snapshot(order, product)
        session.add(order)
        await session.flush()
        for item in items:
            item.status = StockStatus.RESERVED
            item.order_id = order.id
        if coupon is not None:
            coupon.used_count += 1
            session.add(CouponUsage(coupon_id=coupon.id, user_id=user_id, order_id=order.id))
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return PurchaseResult(order=order, items=items, product=product)


async def _unique_code(session: AsyncSession) -> str:
    for _ in range(5):
        code = random_code("DH")
        if (await session.execute(select(Order.id).where(Order.code == code))).first() is None:
            return code
    raise OrderStateError("Không tạo được mã đơn, thử lại")


async def settle_locked_order(session: AsyncSession, order: Order) -> PurchaseResult:
    """Trừ ví + chốt đơn chờ thanh toán (đơn đã được khóa). KHÔNG commit."""
    if order.status != OrderStatus.AWAITING_PAYMENT:
        raise OrderStateError("Đơn không còn chờ thanh toán")
    await wallet.change_balance(
        session, order.user_id, -order.total, TransactionType.PURCHASE, ref=f"order:{order.id}", note=order.code
    )
    items = list(
        (
            await session.execute(
                select(StockItem)
                .where(StockItem.order_id == order.id, StockItem.status == StockStatus.RESERVED)
                .order_by(StockItem.id)
            )
        ).scalars()
    )
    now = datetime.now(UTC)
    for item in items:
        item.status = StockStatus.SOLD
        item.sold_at = now
    product = await CatalogRepo(session).get_product(order.product_id) if order.product_id else None
    if product is not None and product.delivery_type == DeliveryType.LICENSE:
        items = await xenmeta.issue_keys(session, product, order, order.quantity)  # key sinh khi đã trả tiền
    if items or (product is not None and product.delivery_type == DeliveryType.DIGITAL):
        order.status = OrderStatus.COMPLETED
        order.completed_at = now
        warranty.activate(order, now)
    else:
        order.status = OrderStatus.PENDING  # sản phẩm giao tay
    order.expires_at = None
    await session.flush()
    remaining = await CatalogRepo(session).stock_count(order.product_id) if items and order.product_id else None
    return PurchaseResult(order=order, items=items, remaining_stock=remaining, product=product)


async def pay_awaiting_with_wallet(
    session: AsyncSession, order_id: int, user_id: int, *, referral_default: int = 0
) -> PurchaseResult:
    """Khách bấm 'trả bằng số dư' cho đơn đang chờ chuyển khoản."""
    try:
        order = await _lock_order(session, order_id)
        if order is None or order.user_id != user_id:
            raise OrderStateError("Không tìm thấy đơn")
        result = await settle_locked_order(session, order)
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    result.referral = await _reward_referrer(session, order_id, referral_default)
    return result


async def cancel_awaiting_by_user(session: AsyncSession, order_id: int, user_id: int) -> Order:
    order = await OrderRepo(session).get(order_id)
    if order is None or order.user_id != user_id:
        raise OrderStateError("Không tìm thấy đơn")
    if order.status != OrderStatus.AWAITING_PAYMENT:
        raise OrderStateError("Đơn không còn chờ thanh toán")
    return (await cancel_order(session, order_id, "Khách hủy")).order


async def find_order_for_payment(session: AsyncSession, content: str) -> Order | None:
    """Tìm (và khóa) đơn có mã nằm trong nội dung chuyển khoản."""
    for code in ORDER_CODE_RE.findall(content.upper()):
        stmt = select(Order).where(Order.code == code).with_for_update().execution_options(populate_existing=True)
        order = (await session.execute(stmt)).scalar_one_or_none()
        if order is not None:
            return order
    return None


async def expire_orders(session: AsyncSession, *, now: datetime | None = None, limit: int = 100) -> list[Order]:
    """Hủy các đơn chờ chuyển khoản đã quá hạn (+ân hạn), trả hàng về kho. Tự commit."""
    cutoff = (now or datetime.now(UTC)) - EXPIRY_GRACE
    try:
        stmt = (
            select(Order)
            .where(Order.status == OrderStatus.AWAITING_PAYMENT, Order.expires_at < cutoff)
            .order_by(Order.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        orders = list((await session.execute(stmt)).scalars())
        for order in orders:
            await _release_reservation(session, order)
            order.status = OrderStatus.EXPIRED
            order.expires_at = None
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return orders


async def complete_manual_order(session: AsyncSession, order_id: int, content: str) -> Order:
    order = await OrderRepo(session).get(order_id)
    if order is None:
        raise OrderStateError("Không tìm thấy đơn")
    if order.status != OrderStatus.PENDING:
        raise OrderStateError("Đơn không ở trạng thái chờ xử lý")
    order.status = OrderStatus.COMPLETED
    order.note = content
    order.completed_at = datetime.now(UTC)
    warranty.activate(order, order.completed_at)  # giao tay: bảo hành tính từ lúc admin giao
    await session.commit()
    return order


async def delivered_contents(session: AsyncSession, order: Order) -> list[str]:
    items = await CatalogRepo(session).sold_items_of_order(order.id)
    if items:
        return [i.content for i in items]
    if order.note and order.status == OrderStatus.COMPLETED:
        return [order.note]
    return []
