from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.modules.shop.config import Settings
from app.modules.shop.db.models import TransactionType, User
from app.modules.shop.services import game
from app.modules.shop.services import order as order_service
from app.modules.shop.services.payment.base import PaymentEvent
from app.modules.shop.services.payment.processing import process_payment
from tests.shop.api.helpers import H, login  # noqa: F401
from tests.shop.conftest import make_product, make_user

ADMIN = 900


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        bot_token="1:x",
        stock_encryption_key="k" * 44,
        admin_ids=[ADMIN],
        web_base_url="http://testserver",
    )


UNAUTH_PATHS = [
    "/admin",
    "/admin/",
    "/admin/assets/app.css",
    "/admin/assets/js/main.js",
    "/admin/assets/v/abc/js/core.js",
    "/admin/assets/vendor/three-0.170.0.module.min.js",
    "/api/shop/me",
    "/api/shop/dashboard",
    "/admin/login",
    "/admin/login?token=abc.def",
]


_COMPARED_HEADERS = ("Content-Type", "Cache-Control", "X-Frame-Options", "X-Content-Type-Options", "Referrer-Policy")


async def _missing_page_signature(resp) -> tuple:
    return (resp.status, await resp.text(), tuple(resp.headers.get(h) for h in _COMPARED_HEADERS))


async def test_catalog_and_stock(client):
    await login(client)
    cat = await (await client.post("/api/shop/categories", json={"name": "Facebook"}, headers=H)).json()
    prod = await (
        await client.post(
            "/api/shop/products", json={"category_id": cat["id"], "name": "Via", "price": 15000}, headers=H
        )
    ).json()
    assert prod["stock"] == 0

    resp = await client.post(
        f"/api/shop/products/{prod['id']}/stock", json={"text": "a|1\nb|2\n\na|1\n", "dedupe": True}, headers=H
    )
    assert await resp.json() == {"added": 2, "stock": 2}
    items = await (await client.get(f"/api/shop/products/{prod['id']}/stock")).json()
    assert sorted(i["content"] for i in items) == ["a|1", "b|2"]

    bad = await client.patch(f"/api/shop/products/{prod['id']}", json={"min_qty": 5, "max_qty": 2}, headers=H)
    assert bad.status == 400 and "min_qty" in (await bad.json())["detail"]

    upd = await (await client.patch(f"/api/shop/products/{prod['id']}", json={"price": 20000}, headers=H)).json()
    assert upd["price"] == 20000
    products = await (await client.get("/api/shop/products")).json()
    assert products[0]["stock"] == 2

    assert (await (await client.delete(f"/api/shop/products/{prod['id']}/stock", headers=H)).json())["removed"] == 2
    cats = await (await client.get("/api/shop/categories")).json()
    assert cats[0]["products"] == 1


async def test_sale_event_applies_to_quote_and_topup_bonus(client, session):
    await login(client)
    user = await make_user(session, balance=100_000)
    product = await make_product(session, price=10_000, stock=5)
    now = datetime.now(UTC)
    window = {"starts_at": (now - timedelta(hours=1)).isoformat(), "ends_at": (now + timedelta(hours=1)).isoformat()}

    bad = await client.post("/api/shop/events", json={"name": "x", "type": "sale", "percent": 95, **window}, headers=H)
    assert bad.status == 400

    sale = {"name": "Sale", "type": "sale", "percent": 20, **window}
    ev = await client.post("/api/shop/events", json=sale, headers=H)
    assert (await ev.json())["state"] == "live"
    q = await order_service.quote(session, user.id, product.id, 2)
    assert (q.subtotal, q.sale_discount, q.total) == (20_000, 4_000, 16_000)

    await client.post(
        "/api/shop/events", json={"name": "Nạp x2", "type": "topup_bonus", "percent": 10, **window}, headers=H
    )
    result = await process_payment(session, PaymentEvent("sepay", "t1", 50_000, f"NAP{user.id}"), prefix="NAP")
    assert result.event_bonus == 5_000 and result.balance_after == 155_000


async def test_game_config_prizes_and_spin(client, session, sessionmaker):
    await login(client)
    user = await make_user(session, balance=10_000)
    await client.post("/api/shop/game/prizes", json={"label": "Jackpot", "amount": 5000, "weight": 1}, headers=H)
    cfg = {"enabled": True, "spins_per_day": 1, "cost": 1000}
    resp = await client.put("/api/shop/game/config", json=cfg, headers=H)
    assert (await resp.json())["cost"] == 1000

    tz = _settings().tz
    async with sessionmaker() as s:
        res = await game.spin(s, user.id, tz)
    assert res.prize_label == "Jackpot" and res.balance_after == 14_000 and res.spins_left == 0
    async with sessionmaker() as s:
        with pytest.raises(game.GameError):
            await game.spin(s, user.id, tz)

    data = await (await client.get("/api/shop/game")).json()
    assert data["week"] == {"spins": 1, "collected": 1000, "paid_out": 5000}


async def test_users_balance_and_reports(client, session):
    await login(client)
    user = await make_user(session, user_id=555, balance=0)
    resp = await client.post(f"/api/shop/users/{user.id}/balance", json={"amount": 30000}, headers=H)
    assert (await resp.json())["balance"] == 30000
    over = await client.post(f"/api/shop/users/{user.id}/balance", json={"amount": -99999}, headers=H)
    assert over.status == 400

    assert (await client.post(f"/api/shop/users/{ADMIN}/ban", json={"banned": True}, headers=H)).status == 400
    detail = await (await client.get(f"/api/shop/users/{user.id}")).json()
    assert detail["transactions"][0]["type"] == TransactionType.ADMIN_ADJUST.value

    product = await make_product(session, price=10_000, stock=3)
    await order_service.purchase(session, user.id, product.id, 2)

    summary = await (await client.get("/api/shop/reports/summary")).json()
    assert summary["orders"] == 1 and summary["revenue"] == 20_000
    assert summary["top_products"][0]["quantity"] == 2
    dash = await (await client.get("/api/shop/dashboard")).json()
    assert dash["today"]["revenue"] == 20_000 and dash["stock_total"] == 1

    csv = await client.get("/api/shop/reports/orders.csv")
    assert csv.status == 200 and "Via VN" in await csv.text()
    orders = await (await client.get("/api/shop/orders", params={"q": str(user.id)})).json()
    assert orders["total"] == 1
    users = (await session.execute(select(User))).scalars().all()
    assert len(users) == 1


async def test_pinned_and_uncategorized_products(client, session):
    await login(client)
    cat = await (await client.post("/api/shop/categories", json={"name": "FB"}, headers=H)).json()
    in_cat = await (
        await client.post(
            "/api/shop/products", json={"category_id": cat["id"], "name": "Via", "price": 1000}, headers=H
        )
    ).json()
    loose = await (
        await client.post(
            "/api/shop/products",
            json={"category_id": None, "name": "Proxy", "price": 2000, "is_pinned": True},
            headers=H,
        )
    ).json()
    assert loose["category_id"] is None and loose["category"] is None and loose["is_pinned"] is True

    pinned = await (await client.get("/api/shop/products", params={"pinned": "1"})).json()
    assert [p["id"] for p in pinned] == [loose["id"]]
    none = await (await client.get("/api/shop/products", params={"category_id": "none"})).json()
    assert [p["id"] for p in none] == [loose["id"]]
    bad = await client.patch(f"/api/shop/products/{in_cat['id']}", json={"category_id": 999}, headers=H)
    assert bad.status == 400

    # Xóa danh mục: sản phẩm không bị xóa, chuyển sang không danh mục
    assert (await client.delete(f"/api/shop/categories/{cat['id']}", headers=H)).status == 200
    products = {p["id"]: p for p in await (await client.get("/api/shop/products")).json()}
    assert products[in_cat["id"]]["category_id"] is None

    # Sản phẩm không danh mục vẫn mua được, chỉ nhận sale toàn shop
    user = await make_user(session, balance=10_000)
    now = datetime.now(UTC)
    window = {"starts_at": (now - timedelta(hours=1)).isoformat(), "ends_at": (now + timedelta(hours=1)).isoformat()}
    cat2 = await (await client.post("/api/shop/categories", json={"name": "Other"}, headers=H)).json()
    await client.post(
        "/api/shop/events",
        json={"name": "s", "type": "sale", "percent": 50, "category_id": cat2["id"], **window},
        headers=H,
    )
    q = await order_service.quote(session, user.id, loose["id"], 1)
    assert q.sale_percent == 0 and q.total == 2000
    await client.post("/api/shop/events", json={"name": "all", "type": "sale", "percent": 10, **window}, headers=H)
    q = await order_service.quote(session, user.id, loose["id"], 1)
    assert q.sale_percent == 10 and q.total == 1800


async def test_icons_styles_and_shop_layout(client):
    await login(client)
    resp = await client.post(
        "/api/shop/categories",
        json={"name": "Adobe", "icon": " 5368324170671202286 ", "button_style": "primary"},
        headers=H,
    )
    cat = await resp.json()
    assert cat["icon"] == "5368324170671202286" and cat["button_style"] == "primary"
    bad = await client.patch(f"/api/shop/categories/{cat['id']}", json={"button_style": "rainbow"}, headers=H)
    assert bad.status == 400
    bad = await client.patch(f"/api/shop/categories/{cat['id']}", json={"icon": "x" * 30}, headers=H)
    assert bad.status == 400
    cleared = await (
        await client.patch(f"/api/shop/categories/{cat['id']}", json={"icon": "", "button_style": ""}, headers=H)
    ).json()
    assert cleared["icon"] is None and cleared["button_style"] is None
    prod = await (
        await client.post(
            "/api/shop/products",
            json={"category_id": None, "name": "Slot", "price": 1, "icon": "🔥", "button_style": "danger"},
            headers=H,
        )
    ).json()
    assert prod["icon"] == "🔥" and prod["button_style"] == "danger"

    assert (await (await client.get("/api/shop/shop-layout")).json())["category_columns"] == 3
    cfg = {"category_columns": 2, "order": "products_first", "show_stock": False}
    assert (await (await client.put("/api/shop/shop-layout", json=cfg, headers=H)).json()) == cfg
    bad = await client.put("/api/shop/shop-layout", json={"category_columns": 9, "order": "x"}, headers=H)
    assert bad.status == 400
