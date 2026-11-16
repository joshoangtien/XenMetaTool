"""API: sản phẩm bán key XenMetaTool, danh sách gói, liên kết Telegram cho người dùng đã đăng nhập."""

from sqlalchemy import select, update

from app.modules.shop.db.models import LinkToken, User
from app.modules.shop.services import xenmeta
from tests.shop.conftest import make_user


async def test_license_product_and_plans(client):
    plans = await (await client.get("/api/shop/license-plans")).json()
    assert [p["id"] for p in plans] == ["pro", "business"]

    bad = await client.post("/api/shop/products", json={"name": "Key", "price": 1, "delivery_type": "license"})
    assert bad.status == 400 and "Gói" in (await bad.json())["detail"]
    resp = await client.post(
        "/api/shop/products",
        json={
            "name": "XenMeta Pro 30 ngày",
            "price": 99_000,
            "delivery_type": "license",
            "license_plan": "pro",
            "license_days": 30,
        },
    )
    product = await resp.json()
    assert resp.status == 201 and (product["license_plan"], product["license_days"]) == ("pro", 30)
    resp = await client.patch(f"/api/shop/products/{product['id']}", json={"license_days": None})
    assert (await resp.json())["license_days"] is None  # trọn đời
    resp = await client.patch(f"/api/shop/products/{product['id']}", json={"license_days": 9999})
    assert resp.status == 400


async def test_account_link_endpoints(client, session):
    me = await (await client.get("/api/shop/me")).json()
    uid = me["user"]["user_id"]
    state = await (await client.get("/api/shop/account-link")).json()
    assert state["linked"] is False and state["telegram"] is None

    resp = await client.post("/api/shop/account-link")
    data = await resp.json()
    assert resp.status == 201 and data["command"].startswith("/start link_") and data["expires_at"]
    token = data["command"].removeprefix(f"/start {xenmeta.LINK_PREFIX}")
    rows = list((await session.execute(select(LinkToken))).scalars())
    assert [r.xenmeta_user_id for r in rows] == [uid] and rows[0].token_hash != token  # chỉ lưu hash
    await client.post("/api/shop/account-link")  # tạo lại: mã cũ bị thay
    assert len(list((await session.execute(select(LinkToken))).scalars())) == 1

    await make_user(session, user_id=6001, username="khach6001")
    await session.execute(update(User).where(User.id == 6001).values(xenmeta_user_id=uid))
    await session.commit()
    state = await (await client.get("/api/shop/account-link")).json()
    assert state["linked"] and state["telegram"]["username"] == "khach6001"

    assert (await (await client.delete("/api/shop/account-link")).json())["removed"] is True
    assert (await (await client.get("/api/shop/account-link")).json())["linked"] is False


async def test_account_link_needs_login_only(client):
    assert (await client.anon_get("/api/shop/account-link")).status == 401


async def test_account_link_without_shop_permissions(client):
    import uuid

    from tests.conftest import PASSWORD

    email = f"khach-{uuid.uuid4().hex[:6]}@example.com"
    r = await client.post("/api/users", json={"email": email, "password": PASSWORD, "roles": []})
    assert r.status == 201, await r.text()
    http = client.http
    admin_auth = http.headers.pop("Authorization")
    r = await http.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    http.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    try:
        assert (await client.get("/api/shop/account-link")).status == 200
        assert (await client.post("/api/shop/account-link")).status == 201
        assert (await client.get("/api/shop/products")).status == 403
    finally:
        http.headers["Authorization"] = admin_auth
