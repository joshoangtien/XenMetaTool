"""Sản phẩm nội dung cố định (tool/TUT) + nội dung gửi kèm + file."""

import pytest

from app.modules.shop.db.models import DeliveryType, OrderStatus
from app.modules.shop.services import order as order_service
from app.modules.shop.services.errors import InvalidQuantity, OrderStateError
from app.modules.shop.services.payment.base import PaymentEvent
from app.modules.shop.services.payment.processing import process_payment
from tests.shop.conftest import make_product, make_user


async def test_digital_unlimited_and_qty_one(session):
    product = await make_product(session, price=99_000, delivery_type=DeliveryType.DIGITAL)
    pid = product.id
    for uid in (1001, 1002, 1003):
        await make_user(session, user_id=uid, balance=200_000)
        res = await order_service.purchase(session, uid, pid, 1)
        assert res.order.status == OrderStatus.COMPLETED and res.items == [] and res.product.id == pid
        assert res.remaining_stock is None
    with pytest.raises(InvalidQuantity):
        await order_service.purchase(session, 1001, pid, 2)


async def test_once_per_user(session):
    product = await make_product(session, price=10_000, delivery_type=DeliveryType.DIGITAL, once_per_user=True)
    await make_user(session, user_id=2001, balance=100_000)
    pid = product.id
    await order_service.purchase(session, 2001, pid, 1)
    with pytest.raises(OrderStateError):
        await order_service.quote(session, 2001, pid, 1)
    with pytest.raises(OrderStateError):
        await order_service.purchase(session, 2001, pid, 1)
    with pytest.raises(OrderStateError):
        await order_service.create_awaiting_order(session, 2001, pid, 1)


async def test_digital_via_qr_payment_completes(session):
    product = await make_product(session, price=50_000, delivery_type=DeliveryType.DIGITAL)
    user = await make_user(session, user_id=3001)
    order = (await order_service.create_awaiting_order(session, user.id, product.id, 1)).order
    result = await process_payment(session, PaymentEvent("sepay", "d1", 50_000, order.code), prefix="NAP")
    assert result.order_paid and result.items == [] and result.product.id == product.id
    await session.refresh(order)
    assert order.status == OrderStatus.COMPLETED
