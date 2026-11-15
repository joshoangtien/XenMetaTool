"""Sản phẩm nội dung cố định (tool/TUT) + nội dung gửi kèm + file."""

import pytest
from aiohttp import FormData
from aiohttp.test_utils import TestClient, TestServer

from app.modules.shop.config import Settings
from app.modules.shop.db.models import DeliveryType, OrderStatus
from app.modules.shop.services import order as order_service
from app.modules.shop.services.errors import InvalidQuantity, OrderStateError
from app.modules.shop.services.payment.base import PaymentEvent
from app.modules.shop.services.payment.processing import process_payment
from app.modules.shop.web.server import create_app
from tests.shop.conftest import make_product, make_user
from tests.shop.test_web import FakeNotifier
from tests.shop.test_web_admin import ADMIN, H, login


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


@pytest.fixture
async def client_small(sessionmaker, tmp_path):
    settings = Settings(
        _env_file=None,
        bot_token="1:x",
        stock_encryption_key="k" * 44,
        admin_ids=[ADMIN],
        web_base_url="http://testserver",
        data_dir=str(tmp_path),
        max_upload_mb=1,
    )
    app = create_app(settings, sessionmaker, FakeNotifier(), {})
    async with TestClient(TestServer(app)) as c:
        c.settings = settings
        yield c


async def test_upload_file_and_notify_buyers(client_small, session, tmp_path):
    client = client_small
    await login(client)
    product = await make_product(session, price=10_000, delivery_type=DeliveryType.DIGITAL)
    await make_user(session, user_id=4001, balance=50_000)
    await order_service.purchase(session, 4001, product.id, 1)

    resp = await client.patch(
        f"/api/admin/products/{product.id}", json={"delivery_note": "Link: https://x.y\nPass: 123"}, headers=H
    )
    assert (await resp.json())["delivery_note"].startswith("Link")

    form = FormData()
    form.add_field("file", b"PK\x03\x04 tool bytes", filename="../../evil Tool v2.zip")
    resp = await client.post(f"/api/admin/products/{product.id}/file", data=form, headers=H)
    data = await resp.json()
    assert resp.status == 200 and data["file_name"] == "evil Tool v2.zip" and data["file_size"] == 15
    stored = list((tmp_path / "files").iterdir())
    assert len(stored) == 1 and stored[0].suffix == ".zip" and ".." not in stored[0].name

    resp = await client.get(f"/api/admin/products/{product.id}/file")
    assert resp.status == 200 and await resp.read() == b"PK\x03\x04 tool bytes"
    assert "evil%20Tool%20v2.zip" in resp.headers["Content-Disposition"]

    big = FormData()
    big.add_field("file", b"x" * (1024 * 1024 + 10), filename="big.bin")
    resp = await client.post(f"/api/admin/products/{product.id}/file", data=big, headers=H)
    assert resp.status == 400 and "1MB" in (await resp.json())["error"]
    assert len(list((tmp_path / "files").iterdir())) == 1  # file dở dang đã bị xóa

    resp = await client.post(f"/api/admin/products/{product.id}/notify-buyers", json={}, headers=H)
    assert (await resp.json())["queued"] == 1

    resp = await client.delete(f"/api/admin/products/{product.id}/file", headers=H)
    assert (await resp.json())["file_name"] is None
    assert list((tmp_path / "files").iterdir()) == []
    assert (await client.get(f"/api/admin/products/{product.id}/file")).status == 404

    products = await (await client.get("/api/admin/products")).json()
    assert products[0]["sold"] == 1
