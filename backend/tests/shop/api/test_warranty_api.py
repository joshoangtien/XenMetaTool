"""Bản FastAPI (/api/shop) của các test web trong tests/shop/test_warranty.py."""

from app.modules.shop.db.models import Order, User
from app.modules.shop.services import order as order_service
from app.modules.shop.services import warranty
from tests.shop.api.helpers import H, login
from tests.shop.conftest import make_user


async def test_warranty_api(client, session):
    await login(client)
    cat = await (await client.post("/api/shop/categories", json={"name": "FB"}, headers=H)).json()
    bad = await client.post(
        "/api/shop/products",
        json={"category_id": cat["id"], "name": "x", "price": 1, "warranty_unit": "day", "warranty_value": 0},
        headers=H,
    )
    assert bad.status == 400
    body = {"category_id": cat["id"], "name": "Via", "price": 10_000, "warranty_unit": "month", "warranty_value": 3}
    prod = await (await client.post("/api/shop/products", json=body, headers=H)).json()
    assert prod["warranty_label"] == "3 tháng"
    await client.post(f"/api/shop/products/{prod['id']}/stock", json={"text": "a|1\nb|2\nc|3"}, headers=H)

    user = await make_user(session, balance=50_000)
    order = (await order_service.purchase(session, user.id, prod["id"], 1)).order
    claim = await warranty.create_claim(session, order.id, user.id, "die rồi")

    listing = await (await client.get("/api/shop/warranty", params={"status": "open"})).json()
    assert listing["total"] == 1 and listing["open"] == 1 and listing["items"][0]["order"]["code"] == order.code
    detail = await (await client.get(f"/api/shop/warranty/{claim.id}")).json()
    assert detail["stock_available"] == 2 and detail["order"]["items"] == ["a|1"]
    dash = await (await client.get("/api/shop/dashboard")).json()
    assert dash["warranty_open"] == 1

    resp = await client.post(f"/api/shop/warranty/{claim.id}/replace", json={"quantity": 1}, headers=H)
    assert (await resp.json())["status"] == "replaced"
    again = await client.post(f"/api/shop/warranty/{claim.id}/reject", json={"note": "x"}, headers=H)
    assert again.status == 400
    order_row = await session.get(Order, order.id, populate_existing=True)
    assert order_row.warranty_until is not None
    assert (await session.get(User, user.id)) is not None
