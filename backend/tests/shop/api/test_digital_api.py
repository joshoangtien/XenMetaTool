"""Bản FastAPI (/api/shop) của các test web trong tests/shop/test_digital.py."""

from aiohttp import FormData

from app.modules.shop.db.models import DeliveryType
from app.modules.shop.services import order as order_service
from tests.shop.api.helpers import H, login
from tests.shop.conftest import make_product, make_user


async def test_upload_file_and_notify_buyers(client_small, session, tmp_path):
    client = client_small
    await login(client)
    product = await make_product(session, price=10_000, delivery_type=DeliveryType.DIGITAL)
    await make_user(session, user_id=4001, balance=50_000)
    await order_service.purchase(session, 4001, product.id, 1)

    resp = await client.patch(
        f"/api/shop/products/{product.id}", json={"delivery_note": "Link: https://x.y\nPass: 123"}, headers=H
    )
    assert (await resp.json())["delivery_note"].startswith("Link")

    form = FormData()
    form.add_field("file", b"PK\x03\x04 tool bytes", filename="../../evil Tool v2.zip")
    resp = await client.post(f"/api/shop/products/{product.id}/file", data=form, headers=H)
    data = await resp.json()
    assert resp.status == 200 and data["file_name"] == "evil Tool v2.zip" and data["file_size"] == 15
    stored = list((tmp_path / "files").iterdir())
    assert len(stored) == 1 and stored[0].suffix == ".zip" and ".." not in stored[0].name

    resp = await client.get(f"/api/shop/products/{product.id}/file")
    assert resp.status == 200 and await resp.read() == b"PK\x03\x04 tool bytes"
    assert "evil%20Tool%20v2.zip" in resp.headers["Content-Disposition"]

    big = FormData()
    big.add_field("file", b"x" * (1024 * 1024 + 10), filename="big.bin")
    resp = await client.post(f"/api/shop/products/{product.id}/file", data=big, headers=H)
    assert resp.status == 400 and "1MB" in (await resp.json())["detail"]
    assert len(list((tmp_path / "files").iterdir())) == 1  # file dở dang đã bị xóa

    resp = await client.post(f"/api/shop/products/{product.id}/notify-buyers", json={}, headers=H)
    assert (await resp.json())["queued"] == 1

    resp = await client.delete(f"/api/shop/products/{product.id}/file", headers=H)
    assert (await resp.json())["file_name"] is None
    assert list((tmp_path / "files").iterdir()) == []
    assert (await client.get(f"/api/shop/products/{product.id}/file")).status == 404

    products = await (await client.get("/api/shop/products")).json()
    assert products[0]["sold"] == 1
