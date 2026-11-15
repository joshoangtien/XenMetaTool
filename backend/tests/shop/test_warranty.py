"""Bảo hành: thời hạn, yêu cầu, đổi hàng, hoàn tiền, từ chối."""

from datetime import UTC, datetime, timedelta

import pytest

from app.modules.shop.db.models import ClaimStatus, DeliveryType, WarrantyUnit
from app.modules.shop.services import order as order_service
from app.modules.shop.services import warranty
from app.modules.shop.services.errors import OutOfStock
from tests.shop.conftest import make_product, make_user


def test_compute_until_and_labels():
    start = datetime(2026, 1, 31, 10, 0, tzinfo=UTC)
    assert warranty.compute_until(WarrantyUnit.HOUR, 24, start) == start + timedelta(hours=24)
    assert warranty.compute_until(WarrantyUnit.DAY, 7, start) == start + timedelta(days=7)
    assert warranty.compute_until(WarrantyUnit.MONTH, 1, start) == datetime(2026, 2, 28, 10, 0, tzinfo=UTC)
    assert warranty.compute_until(WarrantyUnit.YEAR, 1, start) == datetime(2027, 1, 31, 10, 0, tzinfo=UTC)
    assert warranty.compute_until(WarrantyUnit.LIFETIME, 0, start) is None
    assert warranty.label(WarrantyUnit.MONTH, 3) == "3 tháng"
    assert warranty.label(WarrantyUnit.LIFETIME, 0) == "Trọn đời"
    assert warranty.label(WarrantyUnit.NONE, 5) == "Không bảo hành"
    with pytest.raises(warranty.WarrantyError):
        warranty.validate(WarrantyUnit.DAY, 0)


async def test_snapshot_and_claim_replace(session):
    user = await make_user(session, balance=100_000)
    product = await make_product(session, price=10_000, stock=5, warranty_unit=WarrantyUnit.DAY, warranty_value=7)
    res = await order_service.purchase(session, user.id, product.id, 2)
    order = res.order
    assert order.warranty_unit == WarrantyUnit.DAY and order.warranty_until is not None
    assert warranty.state(order).active

    # Admin đổi điều kiện sản phẩm sau đó không ảnh hưởng đơn cũ
    product.warranty_unit = WarrantyUnit.NONE
    await session.commit()
    claim = await warranty.create_claim(session, order.id, user.id, "acc1 die")
    assert claim.status == ClaimStatus.OPEN
    with pytest.raises(warranty.WarrantyError):
        await warranty.create_claim(session, order.id, user.id, "lại lần nữa")

    result = await warranty.resolve_replace(session, claim.id, 900, quantity=1, note="đổi 1 acc")
    assert result.contents == ["acc2|pass2"] and result.claim.status == ClaimStatus.REPLACED
    contents = await order_service.delivered_contents(session, order)
    assert contents == ["acc0|pass0", "acc1|pass1", "acc2|pass2"]
    with pytest.raises(warranty.WarrantyError):
        await warranty.resolve_refund(session, claim.id, 900, 1000)


async def test_claim_refund_limits_and_reject(session):
    user = await make_user(session, balance=50_000)
    product = await make_product(session, price=20_000, stock=1, warranty_unit=WarrantyUnit.LIFETIME)
    order = (await order_service.purchase(session, user.id, product.id, 1)).order
    uid, oid = user.id, order.id
    assert warranty.state(order).lifetime

    claim = await warranty.create_claim(session, oid, uid, "lỗi")
    claim_id = claim.id  # service rollback khi lỗi -> object bị expire
    with pytest.raises(warranty.WarrantyError):
        await warranty.resolve_refund(session, claim_id, 900, 25_000)  # vượt tổng đơn
    c, _, balance = await warranty.resolve_refund(session, claim_id, 900, 15_000, "hoàn 1 phần")
    assert c.status == ClaimStatus.REFUNDED and balance == 45_000

    c2 = await warranty.create_claim(session, oid, uid, "lỗi tiếp")
    c2_id = c2.id
    with pytest.raises(warranty.WarrantyError):
        await warranty.resolve_refund(session, c2_id, 900, 6_000)  # chỉ còn 5.000 có thể hoàn
    with pytest.raises(warranty.WarrantyError):
        await warranty.reject(session, c2_id, 900, "  ")
    c2, _ = await warranty.reject(session, c2_id, 900, "Lỗi do khách đổi pass")
    assert c2.status == ClaimStatus.REJECTED


async def test_no_warranty_and_expired(session):
    user = await make_user(session, balance=100_000)
    no_wr = await make_product(session, price=1_000, stock=2)
    order = (await order_service.purchase(session, user.id, no_wr.id, 1)).order
    with pytest.raises(warranty.WarrantyError):
        await warranty.create_claim(session, order.id, user.id, "x")

    hourly = await make_product(session, price=1_000, stock=2, warranty_unit=WarrantyUnit.HOUR, warranty_value=1)
    order2 = (await order_service.purchase(session, user.id, hourly.id, 1)).order
    order2.warranty_until = datetime.now(UTC) - timedelta(minutes=1)
    await session.commit()
    with pytest.raises(warranty.WarrantyError):
        await warranty.create_claim(session, order2.id, user.id, "x")


async def test_manual_order_warranty_starts_at_delivery(session):
    user = await make_user(session, balance=100_000)
    product = await make_product(
        session, price=5_000, delivery_type=DeliveryType.MANUAL, warranty_unit=WarrantyUnit.MONTH, warranty_value=1
    )
    order = (await order_service.purchase(session, user.id, product.id, 1)).order
    assert order.warranty_until is None and not warranty.state(order).active
    order = await order_service.complete_manual_order(session, order.id, "done")
    assert order.warranty_until is not None and warranty.state(order).active


async def test_replace_out_of_stock(session):
    user = await make_user(session, balance=100_000)
    product = await make_product(session, price=1_000, stock=1, warranty_unit=WarrantyUnit.DAY, warranty_value=1)
    order = (await order_service.purchase(session, user.id, product.id, 1)).order
    claim = await warranty.create_claim(session, order.id, user.id, "die")
    claim_id = claim.id
    with pytest.raises(OutOfStock):
        await warranty.resolve_replace(session, claim_id, 900, quantity=1)
    res = await warranty.resolve_replace(session, claim_id, 900, content="newacc|newpass")
    assert res.contents == ["newacc|newpass"]
