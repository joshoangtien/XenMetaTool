"""Các endpoint /api/shop chưa có test web cũ: sự kiện, giải thưởng, xóa sản phẩm/hàng, khách, bài viết, bảo hành."""

import io
from datetime import UTC, datetime, timedelta

from app.modules.shop.services import order as order_service
from app.modules.shop.services import warranty
from tests.shop.conftest import make_product, make_user


async def test_events_crud_and_announce(client, session):
    await make_user(session, user_id=8001)
    now = datetime.now(UTC)
    body = {
        "name": "Sale 11/11",
        "type": "sale",
        "percent": 11,
        "starts_at": (now - timedelta(hours=1)).isoformat(),
        "ends_at": (now + timedelta(days=1)).isoformat(),
    }
    resp = await client.post("/api/shop/events", json=body)
    event = await resp.json()
    assert resp.status == 201 and event["state"] == "live"
    resp = await client.patch(f"/api/shop/events/{event['id']}", json={"percent": 20, "is_active": False})
    assert (await resp.json())["percent"] == 20
    assert (await (await client.get("/api/shop/events")).json())[0]["state"] == "off"
    resp = await client.post(f"/api/shop/events/{event['id']}/announce")
    assert (await resp.json())["queued"] == 1
    assert (await client.delete(f"/api/shop/events/{event['id']}")).status == 200
    assert await (await client.get("/api/shop/events")).json() == []


async def test_game_prize_edit_delete(client):
    prize = await (
        await client.post("/api/shop/game/prizes", json={"label": "Nhỏ", "amount": 1000, "weight": 5})
    ).json()
    resp = await client.patch(f"/api/shop/game/prizes/{prize['id']}", json={"weight": 9, "label": "Vừa"})
    assert resp.status == 200
    game = await (await client.get("/api/shop/game")).json()
    assert [(p["label"], p["weight"]) for p in game["prizes"]] == [("Vừa", 9)]
    assert (await client.delete(f"/api/shop/game/prizes/{prize['id']}")).status == 200
    assert (await (await client.get("/api/shop/game")).json())["prizes"] == []


async def test_delete_stock_item_product_and_list_users(client, session):
    product = await make_product(session, price=5_000, stock=2)
    pid = product.id
    for uid in (8101, 8102):
        await make_user(session, user_id=uid, username=f"khach{uid}")
    users = await (await client.get("/api/shop/users", params={"q": "khach8101"})).json()
    assert [u["id"] for u in users["items"]] == [8101]

    items = await (await client.get(f"/api/shop/products/{pid}/stock")).json()
    assert (await client.delete(f"/api/shop/stock/{items[0]['id']}")).status == 200
    products = {p["id"]: p for p in await (await client.get("/api/shop/products")).json()}
    assert products[pid]["stock"] == 1
    assert (await client.delete(f"/api/shop/products/{pid}")).status == 200
    assert all(p["id"] != pid for p in await (await client.get("/api/shop/products")).json())


async def test_get_post(client):
    post = await (await client.post("/api/shop/posts", json={"title": "Bài A"})).json()
    got = await (await client.get(f"/api/shop/posts/{post['id']}")).json()
    assert got["title"] == "Bài A" and got["content"]["type"] == "doc"


class _FakeBot:
    async def download(self, file_id):
        assert file_id == "tg-photo-1"
        return io.BytesIO(b"\xff\xd8\xff jpeg")


async def test_warranty_refund_and_photo(client, session):
    product = await make_product(session, price=40_000, stock=1, warranty_unit="day", warranty_value=7)
    await make_user(session, user_id=8201, balance=100_000)
    order = (await order_service.purchase(session, 8201, product.id, 1)).order
    claim = await warranty.create_claim(session, order.id, 8201, "acc lỗi", photo_file_id="tg-photo-1")
    claim_id = claim.id

    client.notifier.bot = _FakeBot()
    photo = await client.get(f"/api/shop/warranty/{claim_id}/photo")
    assert photo.status == 200 and photo.headers["content-type"] == "image/jpeg"
    assert (await photo.read()).startswith(b"\xff\xd8\xff")

    resp = await client.post(f"/api/shop/warranty/{claim_id}/refund", json={"amount": 15_000, "note": "hoàn 1 phần"})
    assert resp.status == 200, await resp.text()
    detail = await (await client.get(f"/api/shop/warranty/{claim_id}")).json()
    assert detail["status"] == "refunded" and detail["refunded_total"] == 15_000
    user = await (await client.get("/api/shop/users/8201")).json()
    assert user["balance"] == 100_000 - 40_000 + 15_000
