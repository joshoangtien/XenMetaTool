from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.modules.shop.config import Settings
from app.modules.shop.db.models import TransactionType, User
from app.modules.shop.services import game
from app.modules.shop.services import order as order_service
from app.modules.shop.services.payment.base import PaymentEvent
from app.modules.shop.services.payment.processing import process_payment
from app.modules.shop.web.auth import make_login_link
from tests.shop.conftest import make_product, make_user

ADMIN = 900
H = {"X-Admin-Request": "1"}


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        bot_token="1:x",
        stock_encryption_key="k" * 44,
        admin_ids=[ADMIN],
        web_base_url="http://testserver",
    )


async def login(client) -> None:
    link = make_login_link(client.settings, ADMIN)
    path = link.removeprefix("http://testserver")
    resp = await client.get(path, allow_redirects=False)
    assert resp.status == 302 and resp.headers["Location"] == "/admin/"


UNAUTH_PATHS = [
    "/admin",
    "/admin/",
    "/admin/assets/app.css",
    "/admin/assets/js/main.js",
    "/admin/assets/v/abc/js/core.js",
    "/admin/assets/vendor/three-0.170.0.module.min.js",
    "/api/admin/me",
    "/api/admin/dashboard",
    "/admin/login",
    "/admin/login?token=abc.def",
]


_COMPARED_HEADERS = ("Content-Type", "Cache-Control", "X-Frame-Options", "X-Content-Type-Options", "Referrer-Policy")


async def _missing_page_signature(resp) -> tuple:
    return (resp.status, await resp.text(), tuple(resp.headers.get(h) for h in _COMPARED_HEADERS))


async def test_unauthenticated_admin_is_indistinguishable_from_404(client):
    baseline = await _missing_page_signature(await client.get("/khong-ton-tai-abc"))
    assert baseline[0] == 404 and "Trang không tồn tại" in baseline[1]  # trang 404 có giao diện
    for path in UNAUTH_PATHS:
        resp = await client.get(path, allow_redirects=False)
        assert await _missing_page_signature(resp) == baseline, path
        assert "Set-Cookie" not in resp.headers
    writes = [("POST", "/api/admin/categories"), ("DELETE", "/api/admin/products/1"), ("POST", "/api/admin/logout")]
    for method, path in writes:
        resp = await client.request(method, path, headers=H, json={})
        assert await _missing_page_signature(resp) == baseline, (method, path)
    # Link đăng nhập của người không phải admin cũng 404 y hệt
    resp = await client.get(make_login_link(client.settings, 12345).removeprefix("http://testserver"))
    assert await _missing_page_signature(resp) == baseline
    # Trang 404 không nhắc gì tới admin / cách đăng nhập
    assert "/web" not in baseline[1] and "admin" not in baseline[1].lower()


async def test_authenticated_api_404_stays_json(client):
    await login(client)
    resp = await client.get("/api/admin/orders/999999")
    assert resp.status == 404 and (await resp.json())["error"]


async def test_auth_flow(client):
    link = make_login_link(client.settings, ADMIN).removeprefix("http://testserver")
    assert (await client.get(link, allow_redirects=False)).status == 302
    # Link chỉ dùng được 1 lần (lần 2 -> 404)
    assert (await client.get(link, allow_redirects=False)).status == 404

    me = await (await client.get("/api/admin/me")).json()
    assert me["admin_id"] == ADMIN
    # Request ghi thiếu header chống CSRF bị chặn
    assert (await client.post("/api/admin/categories", json={"name": "X"})).status == 403
    assert (await client.post("/api/admin/categories", json={"name": "X"}, headers=H)).status == 201

    assert (await client.post("/api/admin/logout", headers=H)).status == 200
    assert (await client.get("/api/admin/me")).status == 404
    resp = await client.get("/admin/")
    assert resp.status == 404 and "Trang không tồn tại" in await resp.text()


async def test_admin_page_served(client):
    await login(client)
    resp = await client.get("/admin/")
    assert resp.status == 200 and "Shop Control" in await resp.text()
    html = await resp.text()
    ver = html.split("/admin/assets/v/")[1].split("/")[0]
    assert f'src="/admin/assets/v/{ver}/js/main.js"' in html and f'href="/admin/assets/v/{ver}/app.css"' in html
    core = await client.get(f"/admin/assets/v/{ver}/js/core.js")
    assert core.status == 200 and "immutable" in core.headers["Cache-Control"]
    assert "export function fileSize" in await core.text()
    old = await client.get("/admin/assets/v/oldversion/js/core.js")
    assert old.status == 200 and old.headers["Cache-Control"] == "no-cache"
    assert (await client.get(f"/admin/assets/v/{ver}/../../server.py")).status == 404
    assert (await client.get(f"/admin/assets/v/{ver}/%2e%2e/%2e%2e/server.py")).status == 404
    js = await client.get("/admin/assets/js/main.js")
    assert js.status == 200 and js.headers["Cache-Control"] == "no-cache"
    vendor = await client.get("/admin/assets/vendor/three-0.170.0.module.min.js")
    assert "immutable" in vendor.headers["Cache-Control"]


async def test_catalog_and_stock(client):
    await login(client)
    cat = await (await client.post("/api/admin/categories", json={"name": "Facebook"}, headers=H)).json()
    prod = await (
        await client.post(
            "/api/admin/products", json={"category_id": cat["id"], "name": "Via", "price": 15000}, headers=H
        )
    ).json()
    assert prod["stock"] == 0

    resp = await client.post(
        f"/api/admin/products/{prod['id']}/stock", json={"text": "a|1\nb|2\n\na|1\n", "dedupe": True}, headers=H
    )
    assert await resp.json() == {"added": 2, "stock": 2}
    items = await (await client.get(f"/api/admin/products/{prod['id']}/stock")).json()
    assert sorted(i["content"] for i in items) == ["a|1", "b|2"]

    bad = await client.patch(f"/api/admin/products/{prod['id']}", json={"min_qty": 5, "max_qty": 2}, headers=H)
    assert bad.status == 400 and "min_qty" in (await bad.json())["error"]

    upd = await (await client.patch(f"/api/admin/products/{prod['id']}", json={"price": 20000}, headers=H)).json()
    assert upd["price"] == 20000
    products = await (await client.get("/api/admin/products")).json()
    assert products[0]["stock"] == 2

    assert (await (await client.delete(f"/api/admin/products/{prod['id']}/stock", headers=H)).json())["removed"] == 2
    cats = await (await client.get("/api/admin/categories")).json()
    assert cats[0]["products"] == 1


async def test_sale_event_applies_to_quote_and_topup_bonus(client, session):
    await login(client)
    user = await make_user(session, balance=100_000)
    product = await make_product(session, price=10_000, stock=5)
    now = datetime.now(UTC)
    window = {"starts_at": (now - timedelta(hours=1)).isoformat(), "ends_at": (now + timedelta(hours=1)).isoformat()}

    bad = await client.post("/api/admin/events", json={"name": "x", "type": "sale", "percent": 95, **window}, headers=H)
    assert bad.status == 400

    sale = {"name": "Sale", "type": "sale", "percent": 20, **window}
    ev = await client.post("/api/admin/events", json=sale, headers=H)
    assert (await ev.json())["state"] == "live"
    q = await order_service.quote(session, user.id, product.id, 2)
    assert (q.subtotal, q.sale_discount, q.total) == (20_000, 4_000, 16_000)

    await client.post(
        "/api/admin/events", json={"name": "Nạp x2", "type": "topup_bonus", "percent": 10, **window}, headers=H
    )
    result = await process_payment(session, PaymentEvent("sepay", "t1", 50_000, f"NAP{user.id}"), prefix="NAP")
    assert result.event_bonus == 5_000 and result.balance_after == 155_000


async def test_game_config_prizes_and_spin(client, session, sessionmaker):
    await login(client)
    user = await make_user(session, balance=10_000)
    await client.post("/api/admin/game/prizes", json={"label": "Jackpot", "amount": 5000, "weight": 1}, headers=H)
    cfg = {"enabled": True, "spins_per_day": 1, "cost": 1000}
    resp = await client.put("/api/admin/game/config", json=cfg, headers=H)
    assert (await resp.json())["cost"] == 1000

    tz = _settings().tz
    async with sessionmaker() as s:
        res = await game.spin(s, user.id, tz)
    assert res.prize_label == "Jackpot" and res.balance_after == 14_000 and res.spins_left == 0
    async with sessionmaker() as s:
        with pytest.raises(game.GameError):
            await game.spin(s, user.id, tz)

    data = await (await client.get("/api/admin/game")).json()
    assert data["week"] == {"spins": 1, "collected": 1000, "paid_out": 5000}


async def test_users_balance_and_reports(client, session):
    await login(client)
    user = await make_user(session, user_id=555, balance=0)
    resp = await client.post(f"/api/admin/users/{user.id}/balance", json={"amount": 30000}, headers=H)
    assert (await resp.json())["balance"] == 30000
    over = await client.post(f"/api/admin/users/{user.id}/balance", json={"amount": -99999}, headers=H)
    assert over.status == 400

    assert (await client.post(f"/api/admin/users/{ADMIN}/ban", json={"banned": True}, headers=H)).status == 400
    detail = await (await client.get(f"/api/admin/users/{user.id}")).json()
    assert detail["transactions"][0]["type"] == TransactionType.ADMIN_ADJUST.value

    product = await make_product(session, price=10_000, stock=3)
    await order_service.purchase(session, user.id, product.id, 2)

    summary = await (await client.get("/api/admin/reports/summary")).json()
    assert summary["orders"] == 1 and summary["revenue"] == 20_000
    assert summary["top_products"][0]["quantity"] == 2
    dash = await (await client.get("/api/admin/dashboard")).json()
    assert dash["today"]["revenue"] == 20_000 and dash["stock_total"] == 1

    csv = await client.get("/api/admin/reports/orders.csv")
    assert csv.status == 200 and "Via VN" in await csv.text()
    orders = await (await client.get("/api/admin/orders", params={"q": str(user.id)})).json()
    assert orders["total"] == 1
    users = (await session.execute(select(User))).scalars().all()
    assert len(users) == 1


async def test_pinned_and_uncategorized_products(client, session):
    await login(client)
    cat = await (await client.post("/api/admin/categories", json={"name": "FB"}, headers=H)).json()
    in_cat = await (
        await client.post(
            "/api/admin/products", json={"category_id": cat["id"], "name": "Via", "price": 1000}, headers=H
        )
    ).json()
    loose = await (
        await client.post(
            "/api/admin/products",
            json={"category_id": None, "name": "Proxy", "price": 2000, "is_pinned": True},
            headers=H,
        )
    ).json()
    assert loose["category_id"] is None and loose["category"] is None and loose["is_pinned"] is True

    pinned = await (await client.get("/api/admin/products", params={"pinned": "1"})).json()
    assert [p["id"] for p in pinned] == [loose["id"]]
    none = await (await client.get("/api/admin/products", params={"category_id": "none"})).json()
    assert [p["id"] for p in none] == [loose["id"]]
    bad = await client.patch(f"/api/admin/products/{in_cat['id']}", json={"category_id": 999}, headers=H)
    assert bad.status == 400

    # Xóa danh mục: sản phẩm không bị xóa, chuyển sang không danh mục
    assert (await client.delete(f"/api/admin/categories/{cat['id']}", headers=H)).status == 200
    products = {p["id"]: p for p in await (await client.get("/api/admin/products")).json()}
    assert products[in_cat["id"]]["category_id"] is None

    # Sản phẩm không danh mục vẫn mua được, chỉ nhận sale toàn shop
    user = await make_user(session, balance=10_000)
    now = datetime.now(UTC)
    window = {"starts_at": (now - timedelta(hours=1)).isoformat(), "ends_at": (now + timedelta(hours=1)).isoformat()}
    cat2 = await (await client.post("/api/admin/categories", json={"name": "Other"}, headers=H)).json()
    await client.post(
        "/api/admin/events",
        json={"name": "s", "type": "sale", "percent": 50, "category_id": cat2["id"], **window},
        headers=H,
    )
    q = await order_service.quote(session, user.id, loose["id"], 1)
    assert q.sale_percent == 0 and q.total == 2000
    await client.post("/api/admin/events", json={"name": "all", "type": "sale", "percent": 10, **window}, headers=H)
    q = await order_service.quote(session, user.id, loose["id"], 1)
    assert q.sale_percent == 10 and q.total == 1800


async def test_icons_styles_and_shop_layout(client):
    await login(client)
    resp = await client.post(
        "/api/admin/categories",
        json={"name": "Adobe", "icon": " 5368324170671202286 ", "button_style": "primary"},
        headers=H,
    )
    cat = await resp.json()
    assert cat["icon"] == "5368324170671202286" and cat["button_style"] == "primary"
    bad = await client.patch(f"/api/admin/categories/{cat['id']}", json={"button_style": "rainbow"}, headers=H)
    assert bad.status == 400
    bad = await client.patch(f"/api/admin/categories/{cat['id']}", json={"icon": "x" * 30}, headers=H)
    assert bad.status == 400
    cleared = await (
        await client.patch(f"/api/admin/categories/{cat['id']}", json={"icon": "", "button_style": ""}, headers=H)
    ).json()
    assert cleared["icon"] is None and cleared["button_style"] is None
    prod = await (
        await client.post(
            "/api/admin/products",
            json={"category_id": None, "name": "Slot", "price": 1, "icon": "🔥", "button_style": "danger"},
            headers=H,
        )
    ).json()
    assert prod["icon"] == "🔥" and prod["button_style"] == "danger"

    assert (await (await client.get("/api/admin/shop-layout")).json())["category_columns"] == 3
    cfg = {"category_columns": 2, "order": "products_first", "show_stock": False}
    assert (await (await client.put("/api/admin/shop-layout", json=cfg, headers=H)).json()) == cfg
    bad = await client.put("/api/admin/shop-layout", json={"category_columns": 9, "order": "x"}, headers=H)
    assert bad.status == 400
