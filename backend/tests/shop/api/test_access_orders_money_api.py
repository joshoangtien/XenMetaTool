"""API shop trên FastAPI: đăng nhập/phân quyền shop.*, shop chưa cấu hình, đơn hàng, tiền, mã giảm giá, webhook."""

import json
import uuid

from pydantic import SecretStr

from app.modules.shop import runtime
from app.modules.shop.db.models import DeliveryType, OrderStatus
from app.modules.shop.services import order as order_service
from app.modules.shop.services.payment.base import PaymentEvent
from app.modules.shop.services.payment.processing import process_payment
from tests.conftest import PASSWORD
from tests.shop.api.conftest import login_admin
from tests.shop.conftest import make_product, make_user


async def test_requires_login_and_shop_permissions(client):
    # không đăng nhập -> 401 (không lộ dữ liệu)
    assert (await client.anon_get("/api/shop/dashboard")).status == 401
    me = await (await client.get("/api/shop/me")).json()
    assert me["user"]["email"] and me["timezone"] == "Asia/Ho_Chi_Minh"

    # nhân viên kho: chỉ shop.catalog
    role = f"kho-{uuid.uuid4().hex[:6]}"
    r = await client.post("/api/roles", json={"name": role, "permissions": ["shop.catalog"]})
    assert r.status == 201, await r.text()
    email = f"kho-{uuid.uuid4().hex[:6]}@example.com"
    r = await client.post("/api/users", json={"email": email, "password": PASSWORD, "roles": [role]})
    assert r.status == 201, await r.text()

    http = client.http
    admin_auth = http.headers.pop("Authorization")
    r = await http.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    http.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    try:
        assert (await client.get("/api/shop/products")).status == 200
        for path in ("/api/shop/payments", "/api/shop/dashboard", "/api/shop/orders", "/api/shop/posts"):
            resp = await client.get(path)
            assert resp.status == 403, path
            assert "shop." in (await resp.json())["detail"]
    finally:
        http.headers["Authorization"] = admin_auth


async def test_unconfigured_shop_returns_503(client):
    saved = runtime._runtime
    runtime.install(None)
    try:
        resp = await client.get("/api/shop/products")
        assert resp.status == 503 and (await resp.json())["code"] == "shop.unconfigured"
        # blog public coi như không tồn tại
        assert (await client.anon_get("/blog")).status == 404
    finally:
        runtime.install(saved)


async def test_orders_deliver_and_cancel(client, session):
    manual = await make_product(session, price=50_000, delivery_type=DeliveryType.MANUAL)
    stock = await make_product(session, price=10_000, stock=3)
    manual_id, stock_id = manual.id, stock.id
    await make_user(session, user_id=7001, balance=200_000)
    pending = (await order_service.purchase(session, 7001, manual_id, 1)).order
    awaiting = (await order_service.create_awaiting_order(session, 7001, stock_id, 2, hold_minutes=15)).order
    pending_id, awaiting_id = pending.id, awaiting.id

    listing = await (await client.get("/api/shop/orders", params={"status": "pending"})).json()
    assert [o["id"] for o in listing["items"]] == [pending_id]

    resp = await client.post(f"/api/shop/orders/{pending_id}/deliver", json={"content": "key-ABC"})
    assert resp.status == 200, await resp.text()
    detail = await (await client.get(f"/api/shop/orders/{pending_id}")).json()
    assert detail["status"] == OrderStatus.COMPLETED.value
    assert any(uid == 7001 and "key-ABC" in text for uid, text in client.notifier.user_msgs)

    resp = await client.post(f"/api/shop/orders/{awaiting_id}/cancel", json={"reason": "Hết hàng"})
    assert resp.status == 200
    assert (await (await client.get(f"/api/shop/orders/{awaiting_id}")).json())["status"] == "cancelled"
    products = {p["id"]: p for p in await (await client.get("/api/shop/products")).json()}
    assert products[stock_id]["stock"] == 3  # hàng giữ cho đơn chờ CK đã về kho

    assert (await client.get("/api/shop/orders/999999")).status == 404


async def test_payments_assign_ledger_and_overview(client, session):
    await make_user(session, user_id=7101)
    unmatched = await process_payment(session, PaymentEvent("sepay", "u-1", 75_000, "chuyen tien"), prefix="NAP")
    pid = unmatched.payment.id

    pending = await (await client.get("/api/shop/payments", params={"status": "pending"})).json()
    assert [p["id"] for p in pending["items"]] == [pid]
    resp = await client.post(f"/api/shop/payments/{pid}/assign", json={"user_id": 7101})
    assert resp.status == 200, await resp.text()
    resp = await client.post(f"/api/shop/payments/{pid}/assign", json={"user_id": 7101})
    assert resp.status == 400  # đã xử lý: không cộng 2 lần

    ledger = await (await client.get("/api/shop/transactions", params={"type": "topup"})).json()
    assert ledger["items"][0]["user_id"] == 7101 and ledger["items"][0]["amount"] == 75_000
    overview = await (await client.get("/api/shop/money/overview")).json()
    assert overview["balance_held"] == 75_000 and overview["unmatched_count"] == 0

    resp = await client.post("/api/shop/users/7101/balance", json={"amount": -5_000, "note": "điều chỉnh"})
    assert (await resp.json())["balance"] == 70_000
    tx = (await (await client.get("/api/shop/users/7101")).json())["transactions"][0]
    assert tx["note"] == "điều chỉnh" and tx["ref"].startswith("web:")  # ghi lại tài khoản XenMeta đã thao tác


async def test_coupons_crud_and_broadcast(client, session):
    for uid in (7201, 7202):
        await make_user(session, user_id=uid)
    resp = await client.post("/api/shop/coupons", json={"code": "sale20", "percent": 20, "max_uses": 5})
    coupon = await resp.json()
    assert resp.status == 201 and coupon["code"] == "SALE20"
    assert (await client.post("/api/shop/coupons", json={"code": "SALE20", "percent": 5})).status == 400
    resp = await client.patch(f"/api/shop/coupons/{coupon['id']}", json={"is_active": False})
    assert (await resp.json())["is_active"] is False
    assert (await client.delete(f"/api/shop/coupons/{coupon['id']}")).status == 200
    assert await (await client.get("/api/shop/coupons")).json() == []

    resp = await client.post("/api/shop/broadcast", json={"text": "Shop có hàng mới"})
    assert (await resp.json())["queued"] == 2


async def test_sepay_webhook_new_path(client, session):
    await make_user(session, user_id=100001)
    client.settings.sepay_api_key = SecretStr("key")
    body = json.dumps({"id": 1, "content": "NAP100001", "transferType": "in", "transferAmount": 20000})
    http = client.http
    auth = http.headers.pop("Authorization")  # webhook không cần (và không dùng) đăng nhập
    try:
        url = "/api/shop/webhook/payment/sepay"
        r = await http.post(url, content=body, headers={"Authorization": "Apikey key"})
        assert r.status_code == 200 and r.json() == {"success": True}
        r = await http.post(url, content=body, headers={"Authorization": "Apikey key"})  # gửi lại: không cộng 2 lần
        assert r.status_code == 200
        assert (await http.post(url, content=body)).status_code == 401
        assert (await http.post("/api/shop/webhook/payment/unknown", content=body)).status_code == 404
    finally:
        http.headers["Authorization"] = auth
    credited = [m for m in client.notifier.user_msgs if m[0] == 100001]
    assert len(credited) == 1
    user = await (await client.get("/api/shop/users/100001")).json()
    assert user["balance"] == 20000

    await login_admin(http)
