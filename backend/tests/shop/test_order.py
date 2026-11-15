import pytest
from sqlalchemy import select

from app.modules.shop.db.models import (
    DeliveryType,
    OrderStatus,
    StockItem,
    StockStatus,
    Transaction,
    TransactionType,
    User,
)
from app.modules.shop.services import coupon as coupon_service
from app.modules.shop.services import order as order_service
from app.modules.shop.services.errors import (
    CouponInvalid,
    InsufficientBalance,
    InvalidQuantity,
    OrderStateError,
    OutOfStock,
    ProductUnavailable,
)
from tests.shop.conftest import make_product, make_user


async def test_purchase_success(session):
    user = await make_user(session, balance=50_000)
    product = await make_product(session, price=10_000, stock=5)

    result = await order_service.purchase(session, user.id, product.id, 3)

    assert result.order.status == OrderStatus.COMPLETED
    assert result.order.total == 30_000
    assert [i.content for i in result.items] == ["acc0|pass0", "acc1|pass1", "acc2|pass2"]
    assert result.remaining_stock == 2
    await session.refresh(user)
    assert user.balance == 20_000

    tx = (await session.execute(select(Transaction))).scalar_one()
    assert tx.amount == -30_000 and tx.balance_after == 20_000 and tx.type == TransactionType.PURCHASE

    sold = (await session.execute(select(StockItem).where(StockItem.status == StockStatus.SOLD))).scalars().all()
    assert len(sold) == 3 and all(i.order_id == result.order.id for i in sold)
    # Lấy lại hàng của đơn
    assert await order_service.delivered_contents(session, result.order) == [i.content for i in result.items]


async def test_stock_content_encrypted_at_rest(session, engine):
    product = await make_product(session, stock=1)
    async with engine.connect() as conn:
        raw = (await conn.exec_driver_sql("SELECT content FROM shop_stock_items")).scalar_one()
    assert raw != "acc0|pass0"
    item = (await session.execute(select(StockItem).where(StockItem.product_id == product.id))).scalar_one()
    assert item.content == "acc0|pass0"


async def test_purchase_insufficient_balance_rolls_back(session):
    user = await make_user(session, balance=5_000)
    product = await make_product(session, price=10_000, stock=5)

    with pytest.raises(InsufficientBalance) as exc:
        await order_service.purchase(session, user.id, product.id, 1)
    assert exc.value.required == 10_000

    await session.refresh(user)
    assert user.balance == 5_000
    available = (
        (await session.execute(select(StockItem).where(StockItem.status == StockStatus.AVAILABLE))).scalars().all()
    )
    assert len(available) == 5


async def test_purchase_out_of_stock(session):
    user = await make_user(session, balance=1_000_000)
    product = await make_product(session, stock=2)
    with pytest.raises(OutOfStock) as exc:
        await order_service.purchase(session, user.id, product.id, 3)
    assert exc.value.available == 2


async def test_purchase_invalid_qty_and_inactive(session):
    user = await make_user(session, balance=1_000_000)
    product = await make_product(session, stock=5, max_qty=2)
    user_id = user.id
    with pytest.raises(InvalidQuantity):
        await order_service.purchase(session, user_id, product.id, 3)
    # service đã rollback -> object bị expire, nạp lại trước khi sửa
    await session.refresh(product)
    product.is_active = False
    await session.commit()
    with pytest.raises(ProductUnavailable):
        await order_service.purchase(session, user_id, product.id, 1)


async def test_manual_order_pending_then_complete(session):
    user = await make_user(session, balance=100_000)
    product = await make_product(session, price=40_000, delivery_type=DeliveryType.MANUAL)

    result = await order_service.purchase(session, user.id, product.id, 2)
    assert result.order.status == OrderStatus.PENDING
    assert result.items == [] and result.remaining_stock is None

    order = await order_service.complete_manual_order(session, result.order.id, "link-da-buff")
    assert order.status == OrderStatus.COMPLETED
    assert await order_service.delivered_contents(session, order) == ["link-da-buff"]
    with pytest.raises(OrderStateError):
        await order_service.complete_manual_order(session, order.id, "x")


async def test_cancel_refunds(session):
    user = await make_user(session, balance=100_000)
    product = await make_product(session, price=40_000, delivery_type=DeliveryType.MANUAL)
    result = await order_service.purchase(session, user.id, product.id, 1)

    await order_service.cancel_order(session, result.order.id, "hết dịch vụ")
    await session.refresh(user)
    assert user.balance == 100_000
    with pytest.raises(OrderStateError):
        await order_service.cancel_order(session, result.order.id)


async def test_coupon_discount_once_per_user(session):
    user = await make_user(session, balance=100_000)
    product = await make_product(session, price=10_000, stock=10)
    await coupon_service.create_coupon(session, "sale20", 20, max_uses=5)
    await session.commit()

    q = await order_service.quote(session, user.id, product.id, 5, "SALE20")
    assert (q.subtotal, q.discount, q.total) == (50_000, 10_000, 40_000)

    result = await order_service.purchase(session, user.id, product.id, 5, "sale20")
    assert result.order.total == 40_000 and result.order.coupon_code == "SALE20"
    await session.refresh(user)
    assert user.balance == 60_000

    user_id, product_id = user.id, product.id
    with pytest.raises(CouponInvalid):
        await order_service.purchase(session, user_id, product_id, 1, "SALE20")
    with pytest.raises(CouponInvalid):
        await order_service.quote(session, user_id, product_id, 1, "NOPE")


async def test_concurrent_purchases_never_oversell(sessionmaker, session):
    from tests.shop.conftest import IS_POSTGRES

    if not IS_POSTGRES:
        pytest.skip("Cần Postgres (TEST_DATABASE_URL) để kiểm tra FOR UPDATE SKIP LOCKED")
    import asyncio

    product = await make_product(session, price=1_000, stock=10)
    user_ids = list(range(200000, 200025))
    for uid in user_ids:
        session.add(User(id=uid, full_name="x", balance=10_000))
    await session.commit()

    async def buy(uid: int):
        async with sessionmaker() as s:
            try:
                return await order_service.purchase(s, uid, product.id, 1)
            except OutOfStock:
                return None

    results = await asyncio.gather(*(buy(uid) for uid in user_ids))
    ok = [r for r in results if r is not None]
    assert len(ok) == 10
    delivered = [i.id for r in ok for i in r.items]
    assert len(delivered) == len(set(delivered)) == 10
