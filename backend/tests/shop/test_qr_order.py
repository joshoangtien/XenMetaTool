"""Thanh toán từng đơn bằng chuyển khoản QR."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.modules.shop.db.models import (
    Coupon,
    DeliveryType,
    Order,
    OrderStatus,
    StockItem,
    Transaction,
    TransactionType,
    User,
)
from app.modules.shop.db.repositories import CatalogRepo
from app.modules.shop.services import coupon as coupon_service
from app.modules.shop.services import order as order_service
from app.modules.shop.services.errors import InsufficientBalance, OrderStateError, OutOfStock
from app.modules.shop.services.payment.base import PaymentEvent
from app.modules.shop.services.payment.processing import ProcessStatus, process_payment
from tests.shop.conftest import make_product, make_user

_txn = iter(range(1, 10_000))


def pay(code: str, amount: int) -> PaymentEvent:
    return PaymentEvent("sepay", f"t{next(_txn)}", amount, f"MBVCB.123 {code} chuyen khoan")


async def _statuses(session, product_id: int) -> dict[str, int]:
    rows = (await session.execute(select(StockItem.status).where(StockItem.product_id == product_id))).scalars()
    out: dict[str, int] = {}
    for s in rows:
        out[s.value] = out.get(s.value, 0) + 1
    return out


async def test_reserve_then_exact_payment_delivers(session):
    user = await make_user(session, balance=0)
    product = await make_product(session, price=10_000, stock=5)
    res = await order_service.create_awaiting_order(session, user.id, product.id, 2)
    order = res.order
    assert order.status == OrderStatus.AWAITING_PAYMENT and order.total == 20_000 and order.expires_at
    assert await _statuses(session, product.id) == {"available": 3, "reserved": 2}
    # Hàng đang giữ không bán cho người khác
    assert await CatalogRepo(session).stock_count(product.id) == 3

    result = await process_payment(session, pay(order.code, 20_000), prefix="NAP")
    assert result.status == ProcessStatus.CREDITED and result.order_paid
    assert [i.content for i in result.items] == ["acc0|pass0", "acc1|pass1"]
    assert result.balance_after == 0 and result.remaining_stock == 3

    await session.refresh(order)
    assert order.status == OrderStatus.COMPLETED
    assert await _statuses(session, product.id) == {"available": 3, "sold": 2}
    types = [t.type for t in (await session.execute(select(Transaction).order_by(Transaction.id))).scalars()]
    assert types == [TransactionType.TOPUP, TransactionType.PURCHASE]
    assert await order_service.delivered_contents(session, order) == ["acc0|pass0", "acc1|pass1"]


async def test_overpay_keeps_excess_in_wallet(session):
    user = await make_user(session, balance=1_000)
    product = await make_product(session, price=10_000, stock=2)
    order = (await order_service.create_awaiting_order(session, user.id, product.id, 1)).order
    result = await process_payment(session, pay(order.code.lower(), 15_000), prefix="NAP")
    assert result.order_paid and result.balance_after == 6_000


async def test_short_payment_then_topup_rest(session):
    user = await make_user(session, balance=0)
    product = await make_product(session, price=50_000, stock=1)
    order = (await order_service.create_awaiting_order(session, user.id, product.id, 1)).order

    first = await process_payment(session, pay(order.code, 30_000), prefix="NAP")
    assert not first.order_paid and first.order_short == 20_000
    await session.refresh(order)
    assert order.status == OrderStatus.AWAITING_PAYMENT

    second = await process_payment(session, pay(order.code, 20_000), prefix="NAP")
    assert second.order_paid and second.balance_after == 0


async def test_pay_awaiting_with_wallet(session):
    user = await make_user(session, balance=5_000)
    product = await make_product(session, price=8_000, stock=1)
    order = (await order_service.create_awaiting_order(session, user.id, product.id, 1)).order
    uid, oid = user.id, order.id  # service rollback khi lỗi -> object bị expire
    with pytest.raises(InsufficientBalance):
        await order_service.pay_awaiting_with_wallet(session, oid, uid)
    with pytest.raises(OrderStateError):
        await order_service.pay_awaiting_with_wallet(session, oid, 999_999)

    await process_payment(session, PaymentEvent("sepay", "nap1", 3_000, f"NAP{uid}"), prefix="NAP")
    res = await order_service.pay_awaiting_with_wallet(session, oid, uid)
    assert res.order.status == OrderStatus.COMPLETED and len(res.items) == 1
    with pytest.raises(OrderStateError):
        await order_service.pay_awaiting_with_wallet(session, oid, uid)


async def test_manual_product_goes_pending_after_payment(session):
    user = await make_user(session)
    product = await make_product(session, price=40_000, delivery_type=DeliveryType.MANUAL)
    order = (await order_service.create_awaiting_order(session, user.id, product.id, 1)).order
    result = await process_payment(session, pay(order.code, 40_000), prefix="NAP")
    assert result.order_paid and result.items == []
    await session.refresh(order)
    assert order.status == OrderStatus.PENDING


async def test_expiry_releases_stock_and_coupon_late_payment_goes_to_wallet(session):
    user = await make_user(session, balance=0)
    product = await make_product(session, price=10_000, stock=3)
    await coupon_service.create_coupon(session, "QR10", 10, max_uses=1)
    await session.commit()
    order = (await order_service.create_awaiting_order(session, user.id, product.id, 3, "qr10")).order
    assert order.total == 27_000
    uid, pid, oid, code = user.id, product.id, order.id, order.code
    with pytest.raises(OutOfStock):
        await order_service.create_awaiting_order(session, uid, pid, 1)

    # Chưa quá hạn + ân hạn thì chưa hủy
    assert await order_service.expire_orders(session) == []
    later = datetime.now(UTC) + timedelta(minutes=15) + order_service.EXPIRY_GRACE + timedelta(seconds=5)
    expired = await order_service.expire_orders(session, now=later)
    assert [o.id for o in expired] == [oid]
    assert await _statuses(session, pid) == {"available": 3}
    coupon = (await session.execute(select(Coupon))).scalar_one()
    await session.refresh(coupon)
    assert coupon.used_count == 0  # mã được dùng lại

    late = await process_payment(session, pay(code, 27_000), prefix="NAP")
    assert late.status == ProcessStatus.CREDITED and not late.order_paid and late.order is not None
    refreshed = await session.get(User, uid, populate_existing=True)
    assert refreshed.balance == 27_000
    order_row = await session.get(Order, oid, populate_existing=True)
    assert order_row.status == OrderStatus.EXPIRED


async def test_admin_cancel_awaiting_releases_without_refund(session):
    user = await make_user(session, balance=0)
    product = await make_product(session, price=10_000, stock=2)
    order = (await order_service.create_awaiting_order(session, user.id, product.id, 2)).order
    res = await order_service.cancel_order(session, order.id, "test")
    assert res.refunded == 0 and res.order.status == OrderStatus.CANCELLED
    assert await _statuses(session, product.id) == {"available": 2}
    refreshed = await session.get(User, user.id, populate_existing=True)
    assert refreshed.balance == 0
