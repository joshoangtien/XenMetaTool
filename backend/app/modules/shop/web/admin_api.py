"""JSON API cho trang quản trị web. Tất cả route nằm dưới /api/admin và đã qua admin_api_guard."""

import asyncio
import math
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import quote

from aiohttp import web
from loguru import logger
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.shop.bot import texts as bot_texts
from app.modules.shop.bot.delivery import send_items
from app.modules.shop.bot.notify import notify_credit
from app.modules.shop.bot.order_flow import cancel_notice
from app.modules.shop.config import Settings
from app.modules.shop.db.models import (
    Category,
    ClaimStatus,
    Coupon,
    DeliveryType,
    Event,
    EventType,
    GamePrize,
    GameSpin,
    Order,
    OrderStatus,
    Payment,
    PaymentStatus,
    Product,
    StockItem,
    StockStatus,
    Transaction,
    TransactionType,
    User,
    WarrantyClaim,
    WarrantyUnit,
)
from app.modules.shop.db.repositories import CatalogRepo, OrderRepo, UserRepo
from app.modules.shop.services import (
    checkin,
    files,
    game,
    referral,
    reports,
    shop_layout,
    stock_files,
    wallet,
    warranty,
)
from app.modules.shop.services import coupon as coupon_service
from app.modules.shop.services import events as events_service
from app.modules.shop.services import order as order_service
from app.modules.shop.services.errors import ServiceError
from app.modules.shop.services.notification import Notifier
from app.modules.shop.services.payment.processing import assign_payment
from app.modules.shop.utils.formatting import esc, money

SESSIONMAKER_KEY = web.AppKey("api_sessionmaker", async_sessionmaker[AsyncSession])
NOTIFIER_KEY = web.AppKey("api_notifier", Notifier)
SETTINGS_KEY = web.AppKey("api_settings", Settings)

routes = web.RouteTableDef()
PAGE_SIZE = 20
MAX_STOCK_LINES = 50_000
_background: set[asyncio.Task] = set()


class BadRequest(Exception):
    pass


# ---------------- helpers ----------------


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).isoformat()


def _parse_dt(value: Any, field: str) -> datetime:
    try:
        dt = datetime.fromisoformat(str(value))
    except ValueError as exc:
        raise BadRequest(f"{field}: thời gian không hợp lệ") from exc
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _parse_date(value: str | None, default: date) -> date:
    if not value:
        return default
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise BadRequest("Ngày không hợp lệ (YYYY-MM-DD)") from exc


def _int(data: dict, key: str, *, default: int | None = None, min_value: int | None = None) -> int:
    value = data.get(key, default)
    if value is None:
        raise BadRequest(f"Thiếu {key}")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise BadRequest(f"{key} phải là số") from exc
    if min_value is not None and number < min_value:
        raise BadRequest(f"{key} phải ≥ {min_value}")
    return number


def _str(data: dict, key: str, *, max_len: int, required: bool = True) -> str:
    value = str(data.get(key) or "").strip()
    if required and not value:
        raise BadRequest(f"Thiếu {key}")
    return value[:max_len]


async def _body(request: web.Request) -> dict:
    try:
        data = await request.json()
    except Exception as exc:  # noqa: BLE001
        raise BadRequest("Body phải là JSON") from exc
    if not isinstance(data, dict):
        raise BadRequest("Body phải là object JSON")
    return data


def _page(request: web.Request) -> int:
    try:
        return max(1, int(request.query.get("page", 1)))
    except ValueError:
        return 1


def _paged(items: list, total: int, page: int) -> dict:
    return {"items": items, "total": total, "page": page, "pages": max(1, math.ceil(total / PAGE_SIZE))}


def _session(request: web.Request) -> AsyncSession:
    return request.app[SESSIONMAKER_KEY]()


def _settings(request: web.Request) -> Settings:
    return request.app[SETTINGS_KEY]


@web.middleware
async def api_errors(
    request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
) -> web.StreamResponse:
    try:
        return await handler(request)
    except (BadRequest, ServiceError) as exc:
        return web.json_response({"error": str(exc)}, status=400)
    except web.HTTPException:
        raise
    except Exception:
        if not request.path.startswith("/api/"):
            raise
        logger.exception("Lỗi API {} {}", request.method, request.path)
        return web.json_response({"error": "Lỗi máy chủ"}, status=500)


# ---------------- serializers ----------------


def category_json(c: Category, product_count: int = 0) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "sort_order": c.sort_order,
        "is_active": c.is_active,
        "products": product_count,
        "icon": c.icon,
        "button_style": c.button_style,
    }


def product_json(p: Product, stock: int = 0, sold: int = 0) -> dict:
    return {
        "id": p.id,
        "category_id": p.category_id,
        "category": p.category.name if p.category else None,
        "is_pinned": p.is_pinned,
        "name": p.name,
        "description": p.description,
        "price": p.price,
        "delivery_type": p.delivery_type.value,
        "min_qty": p.min_qty,
        "max_qty": p.max_qty,
        "sort_order": p.sort_order,
        "is_active": p.is_active,
        "stock": stock,
        "sold": sold,
        "delivery_note": p.delivery_note,
        "once_per_user": p.once_per_user,
        "file_name": p.file_name,
        "file_size": p.file_size,
        "warranty_unit": p.warranty_unit.value,
        "warranty_value": p.warranty_value,
        "warranty_label": warranty.label(p.warranty_unit, p.warranty_value),
        "icon": p.icon,
        "button_style": p.button_style,
    }


_PAID = (OrderStatus.COMPLETED, OrderStatus.PENDING)


async def _sold_counts(session: AsyncSession, ids: list[int]) -> dict[int, int]:
    """Số lượng đã bán = tổng quantity các đơn đã thanh toán (đúng cho cả kho, giao tay, nội dung số)."""
    if not ids:
        return {}
    stmt = (
        select(Order.product_id, func.coalesce(func.sum(Order.quantity), 0))
        .where(Order.product_id.in_(ids), Order.status.in_(_PAID))
        .group_by(Order.product_id)
    )
    return {pid: int(n) for pid, n in (await session.execute(stmt)).all()}


def order_json(o: Order) -> dict:
    return {
        "id": o.id,
        "code": o.code,
        "user_id": o.user_id,
        "product_name": o.product_name,
        "quantity": o.quantity,
        "unit_price": o.unit_price,
        "discount": o.discount,
        "total": o.total,
        "coupon_code": o.coupon_code,
        "status": o.status.value,
        "note": o.note,
        "created_at": _iso(o.created_at),
        "completed_at": _iso(o.completed_at),
        "expires_at": _iso(o.expires_at),
        "warranty_label": warranty.label(o.warranty_unit, o.warranty_value),
        "warranty_until": _iso(o.warranty_until),
        "warranty_active": warranty.state(o).active,
    }


def user_json(u: User) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "full_name": u.full_name,
        "balance": u.balance,
        "is_banned": u.is_banned,
        "referrer_id": u.referrer_id,
        "created_at": _iso(u.created_at),
        "last_seen_at": _iso(u.last_seen_at),
    }


def tx_json(t: Transaction) -> dict:
    return {
        "id": t.id,
        "user_id": t.user_id,
        "amount": t.amount,
        "balance_after": t.balance_after,
        "type": t.type.value,
        "ref": t.ref,
        "note": t.note,
        "created_at": _iso(t.created_at),
    }


def payment_json(p: Payment) -> dict:
    return {
        "id": p.id,
        "user_id": p.user_id,
        "provider": p.provider,
        "provider_txn_id": p.provider_txn_id,
        "amount": p.amount,
        "content": p.content,
        "status": p.status.value,
        "created_at": _iso(p.created_at),
        "paid_at": _iso(p.paid_at),
    }


def coupon_json(c: Coupon) -> dict:
    return {
        "id": c.id,
        "code": c.code,
        "percent": c.percent,
        "max_uses": c.max_uses,
        "used_count": c.used_count,
        "expires_at": _iso(c.expires_at),
        "is_active": c.is_active,
        "owner_user_id": c.owner_user_id,
    }


def event_json(e: Event) -> dict:
    now = datetime.now(UTC)
    starts = e.starts_at if e.starts_at.tzinfo else e.starts_at.replace(tzinfo=UTC)
    ends = e.ends_at if e.ends_at.tzinfo else e.ends_at.replace(tzinfo=UTC)
    if not e.is_active:
        state = "off"
    elif now < starts:
        state = "scheduled"
    elif now >= ends:
        state = "ended"
    else:
        state = "live"
    return {
        "id": e.id,
        "name": e.name,
        "type": e.type.value,
        "percent": e.percent,
        "category_id": e.category_id,
        "starts_at": _iso(starts),
        "ends_at": _iso(ends),
        "is_active": e.is_active,
        "state": state,
    }


def prize_json(p: GamePrize) -> dict:
    return {"id": p.id, "label": p.label, "amount": p.amount, "weight": p.weight, "is_active": p.is_active}


# ---------------- me / dashboard ----------------


@routes.get("/api/admin/me")
async def me(request: web.Request) -> web.Response:
    settings = _settings(request)
    return web.json_response({"admin_id": request["admin_id"], "timezone": settings.timezone})


@routes.get("/api/admin/dashboard")
async def dashboard(request: web.Request) -> web.Response:
    settings = _settings(request)
    tz = settings.tz
    today = datetime.now(tz).date()
    async with _session(request) as session:
        month = await reports.summary(session, today - timedelta(days=29), today, tz)
        week_days = month.days[-7:]
        prev = await reports.summary(session, today - timedelta(days=59), today - timedelta(days=30), tz)
        users_total = await UserRepo(session).count()
        balance_held = (await session.execute(select(func.coalesce(func.sum(User.balance), 0)))).scalar_one()
        pending = (
            await session.execute(select(func.count(Order.id)).where(Order.status == OrderStatus.PENDING))
        ).scalar_one()
        unmatched = (
            await session.execute(select(func.count(Payment.id)).where(Payment.status == PaymentStatus.PENDING))
        ).scalar_one()
        stock_total = (
            await session.execute(select(func.count(StockItem.id)).where(StockItem.status == StockStatus.AVAILABLE))
        ).scalar_one()
        recent = await session.execute(select(Order).order_by(Order.id.desc()).limit(8))
        live_events = await events_service.active_events(session)
        warranty_open = await warranty.count_open(session)
        low = await reports.low_stock(session, settings.low_stock_threshold)
        spins_today = (
            await session.execute(
                select(func.count(GameSpin.id)).where(
                    GameSpin.created_at >= reports.local_day_bounds(today, today, tz)[0]
                )
            )
        ).scalar_one()

    today_point = month.days[-1]
    return web.json_response(
        {
            "today": {
                "revenue": today_point.revenue,
                "orders": today_point.orders,
                "topup": today_point.topup,
                "new_users": today_point.new_users,
            },
            "week": {"revenue": sum(d.revenue for d in week_days), "orders": sum(d.orders for d in week_days)},
            "month": {
                "revenue": month.revenue,
                "orders": month.orders,
                "topup": month.topup,
                "prev_revenue": prev.revenue,
            },
            "series": [
                {"day": d.day.isoformat(), "revenue": d.revenue, "orders": d.orders, "topup": d.topup}
                for d in month.days
            ],
            "top_products": month.top_products[:5],
            "users_total": users_total,
            "balance_held": int(balance_held),
            "pending_orders": pending,
            "unmatched_payments": unmatched,
            "warranty_open": warranty_open,
            "stock_total": stock_total,
            "spins_today": spins_today,
            "low_stock": low,
            "recent_orders": [order_json(o) for o in recent.scalars()],
            "live_events": [event_json(e) for e in live_events],
        }
    )


# ---------------- categories ----------------


@routes.get("/api/admin/categories")
async def list_categories(request: web.Request) -> web.Response:
    async with _session(request) as session:
        cats = await CatalogRepo(session).list_categories(active_only=False)
        counts = dict(
            (
                await session.execute(select(Product.category_id, func.count(Product.id)).group_by(Product.category_id))
            ).all()
        )
    return web.json_response([category_json(c, counts.get(c.id, 0)) for c in cats])


@routes.post("/api/admin/categories")
async def create_category(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        cat = Category(
            name=_str(data, "name", max_len=128),
            sort_order=_int(data, "sort_order", default=0),
            is_active=bool(data.get("is_active", True)),
            icon=shop_layout.clean_icon(data.get("icon")),
            button_style=shop_layout.clean_style(data.get("button_style")),
        )
        session.add(cat)
        await session.commit()
        return web.json_response(category_json(cat), status=201)


@routes.patch("/api/admin/categories/{id:\\d+}")
async def update_category(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        cat = await session.get(Category, int(request.match_info["id"]))
        if cat is None:
            raise web.HTTPNotFound()
        if "name" in data:
            cat.name = _str(data, "name", max_len=128)
        if "sort_order" in data:
            cat.sort_order = _int(data, "sort_order")
        if "is_active" in data:
            cat.is_active = bool(data["is_active"])
        if "icon" in data:
            cat.icon = shop_layout.clean_icon(data["icon"])
        if "button_style" in data:
            cat.button_style = shop_layout.clean_style(data["button_style"])
        await session.commit()
        return web.json_response(category_json(cat))


@routes.delete("/api/admin/categories/{id:\\d+}")
async def delete_category(request: web.Request) -> web.Response:
    async with _session(request) as session:
        cat = await session.get(Category, int(request.match_info["id"]))
        if cat is None:
            raise web.HTTPNotFound()
        await session.delete(cat)
        await session.commit()
    return web.json_response({"ok": True})


# ---------------- products & stock ----------------


def _apply_product_fields(p: Product, data: dict, *, creating: bool) -> None:
    if creating or "name" in data:
        p.name = _str(data, "name", max_len=256)
    if creating or "price" in data:
        p.price = _int(data, "price", min_value=0)
    if "description" in data:
        p.description = _str(data, "description", max_len=4000, required=False)
    if "delivery_type" in data:
        try:
            p.delivery_type = DeliveryType(data["delivery_type"])
        except ValueError as exc:
            raise BadRequest("delivery_type phải là stock hoặc manual") from exc
    if "min_qty" in data:
        p.min_qty = _int(data, "min_qty", min_value=1)
    if "max_qty" in data:
        p.max_qty = _int(data, "max_qty", min_value=1)
    if "sort_order" in data:
        p.sort_order = _int(data, "sort_order")
    if "is_active" in data:
        p.is_active = bool(data["is_active"])
    if "is_pinned" in data:
        p.is_pinned = bool(data["is_pinned"])
    if "icon" in data:
        p.icon = shop_layout.clean_icon(data["icon"])
    if "button_style" in data:
        p.button_style = shop_layout.clean_style(data["button_style"])
    if "once_per_user" in data:
        p.once_per_user = bool(data["once_per_user"])
    if "warranty_unit" in data or "warranty_value" in data:
        try:
            unit = WarrantyUnit(data.get("warranty_unit", p.warranty_unit.value if p.warranty_unit else "none"))
        except ValueError as exc:
            raise BadRequest("warranty_unit không hợp lệ") from exc
        value = _int(data, "warranty_value", default=p.warranty_value or 0, min_value=0)
        p.warranty_unit = unit
        p.warranty_value = warranty.validate(unit, value)
    if "delivery_note" in data:
        p.delivery_note = _str(data, "delivery_note", max_len=3500, required=False)
    if "category_id" in data:
        # null/"" = không danh mục
        p.category_id = _int(data, "category_id") if data["category_id"] not in (None, "", 0) else None
    if (p.min_qty or 1) > (p.max_qty or 100):
        raise BadRequest("min_qty phải ≤ max_qty")


async def _product_with_counts(session: AsyncSession, product_id: int) -> dict:
    p = await CatalogRepo(session).get_product(product_id)
    if p is None:
        raise web.HTTPNotFound()
    stock = await CatalogRepo(session).stock_count(p.id)
    sold = (await _sold_counts(session, [p.id])).get(p.id, 0)
    return product_json(p, stock, sold)


@routes.get("/api/admin/products")
async def list_products(request: web.Request) -> web.Response:
    async with _session(request) as session:
        stmt = select(Product).order_by(Product.is_pinned.desc(), Product.sort_order, Product.id)
        cat = request.query.get("category_id", "")
        if cat == "none":
            stmt = stmt.where(Product.category_id.is_(None))
        elif cat.isdigit():
            stmt = stmt.where(Product.category_id == int(cat))
        if request.query.get("pinned") == "1":
            stmt = stmt.where(Product.is_pinned.is_(True))
        if q := request.query.get("q", "").strip():
            stmt = stmt.where(Product.name.ilike(f"%{q}%"))
        products = list((await session.execute(stmt)).scalars())
        ids = [p.id for p in products]
        stock = await CatalogRepo(session).stock_counts(ids)
        sold = await _sold_counts(session, ids)
    return web.json_response([product_json(p, stock.get(p.id, 0), sold.get(p.id, 0)) for p in products])


@routes.post("/api/admin/products")
async def create_product(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        if data.get("category_id") and await session.get(Category, _int(data, "category_id")) is None:
            raise BadRequest("Danh mục không tồn tại")
        p = Product(min_qty=1, max_qty=100, description="", is_pinned=False)
        _apply_product_fields(p, data, creating=True)
        session.add(p)
        await session.commit()
        return web.json_response(await _product_with_counts(session, p.id), status=201)


@routes.patch("/api/admin/products/{id:\\d+}")
async def update_product(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        p = await CatalogRepo(session).get_product(int(request.match_info["id"]))
        if p is None:
            raise web.HTTPNotFound()
        if data.get("category_id") and await session.get(Category, _int(data, "category_id")) is None:
            raise BadRequest("Danh mục không tồn tại")
        _apply_product_fields(p, data, creating=False)
        await session.commit()
        return web.json_response(await _product_with_counts(session, p.id))


@routes.delete("/api/admin/products/{id:\\d+}")
async def delete_product(request: web.Request) -> web.Response:
    async with _session(request) as session:
        p = await session.get(Product, int(request.match_info["id"]))
        if p is None:
            raise web.HTTPNotFound()
        stored = p.file_path
        await session.delete(p)
        await session.commit()
    files.remove_stored(_settings(request), stored)
    return web.json_response({"ok": True})


@routes.post("/api/admin/products/{id:\\d+}/file")
async def upload_product_file(request: web.Request) -> web.Response:
    """Upload file giao cho khách (tool, TUT...). multipart/form-data, field 'file'."""
    settings = _settings(request)
    try:
        reader = await request.multipart()
        field = await reader.next()
    except Exception as exc:  # noqa: BLE001
        raise BadRequest("Cần gửi multipart/form-data có field 'file'") from exc
    while field is not None and field.name != "file":
        field = await reader.next()
    if field is None or not field.filename:
        raise BadRequest("Thiếu file")
    async with _session(request) as session:
        p = await session.get(Product, int(request.match_info["id"]))
        if p is None:
            raise web.HTTPNotFound()
        stored, display, size = await files.save_stream(settings, field.filename, field)
        old = p.file_path
        p.file_path, p.file_name, p.file_size, p.file_tg_id = stored, display, size, None
        await session.commit()
        files.remove_stored(settings, old)
        return web.json_response(await _product_with_counts(session, p.id))


@routes.get("/api/admin/products/{id:\\d+}/file")
async def download_product_file(request: web.Request) -> web.StreamResponse:
    """Tải về file giao kèm đã upload (giữ tên gốc)."""
    async with _session(request) as session:
        p = await session.get(Product, int(request.match_info["id"]))
    if p is None or not p.file_path:
        raise web.HTTPNotFound()
    try:
        path = files.stored_path(_settings(request), p.file_path)
    except ValueError as exc:
        raise web.HTTPNotFound() from exc
    if not path.is_file():
        raise BadRequest("File không còn trên máy chủ (có thể đã bị xóa khỏi DATA_DIR) — hãy upload lại")
    return web.FileResponse(
        path,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(p.file_name or path.name)}",
            "Content-Type": "application/octet-stream",
            "Cache-Control": "no-store",
        },
    )


@routes.delete("/api/admin/products/{id:\\d+}/file")
async def delete_product_file(request: web.Request) -> web.Response:
    async with _session(request) as session:
        p = await session.get(Product, int(request.match_info["id"]))
        if p is None:
            raise web.HTTPNotFound()
        old = p.file_path
        p.file_path = p.file_name = p.file_size = p.file_tg_id = None
        await session.commit()
        files.remove_stored(_settings(request), old)
        return web.json_response(await _product_with_counts(session, p.id))


@routes.post("/api/admin/products/{id:\\d+}/notify-buyers")
async def notify_buyers(request: web.Request) -> web.Response:
    """Báo cho những người đã mua (vd tool có bản cập nhật) — họ tải lại trong mục Đơn hàng."""
    data = await _body(request)
    note = _str(data, "text", max_len=2000, required=False)
    async with _session(request) as session:
        p = await session.get(Product, int(request.match_info["id"]))
        if p is None:
            raise web.HTTPNotFound()
        rows = await session.execute(
            select(Order.user_id).where(Order.product_id == p.id, Order.status == OrderStatus.COMPLETED).distinct()
        )
        user_ids = [uid for (uid,) in rows.all()]
        name = p.name
    text = f"🔄 <b>{esc(name)}</b> có cập nhật mới!"
    if note:
        text += f"\n\n{esc(note)}"
    text += "\n\nTải bản mới: 📦 Đơn hàng → chọn đơn → 📥 Tải lại hàng."
    return await _start_broadcast(request, text, user_ids=user_ids)


@routes.get("/api/admin/products/{id:\\d+}/stock")
async def preview_stock(request: web.Request) -> web.Response:
    status = StockStatus.SOLD if request.query.get("status") == "sold" else StockStatus.AVAILABLE
    async with _session(request) as session:
        rows = (
            await session.execute(
                select(StockItem)
                .where(StockItem.product_id == int(request.match_info["id"]), StockItem.status == status)
                .order_by(StockItem.id.desc())
                .limit(100)
            )
        ).scalars()
        items = [
            {
                "id": i.id,
                "content": stock_files.label(i.content),
                "is_file": stock_files.is_file(i.content),
                "order_id": i.order_id,
                "created_at": _iso(i.created_at),
            }
            for i in rows
        ]
    return web.json_response(items)


@routes.post("/api/admin/products/{id:\\d+}/stock")
async def add_stock(request: web.Request) -> web.Response:
    data = await _body(request)
    raw = str(data.get("text") or "")
    lines = [line.strip() for line in raw.replace("\r\n", "\n").split("\n") if line.strip()]
    if data.get("dedupe"):
        lines = list(dict.fromkeys(lines))
    if not lines:
        raise BadRequest("Không có dòng hàng nào")
    if len(lines) > MAX_STOCK_LINES:
        raise BadRequest(f"Tối đa {MAX_STOCK_LINES} dòng mỗi lần")
    async with _session(request) as session:
        repo = CatalogRepo(session)
        p = await repo.get_product(int(request.match_info["id"]))
        if p is None:
            raise web.HTTPNotFound()
        await repo.add_stock(p.id, lines)
        await session.commit()
        return web.json_response({"added": len(lines), "stock": await repo.stock_count(p.id)})


@routes.post("/api/admin/products/{id:\\d+}/stock/files")
async def add_stock_files(request: web.Request) -> web.Response:
    """Nhập hàng dạng file: multipart nhiều field 'file'. File .zip tự bung, mỗi file/thư mục = 1 item."""
    settings = _settings(request)
    limit = settings.max_upload_mb * 1024 * 1024
    try:
        reader = await request.multipart()
    except Exception as exc:  # noqa: BLE001
        raise BadRequest("Cần gửi multipart/form-data có field 'file'") from exc
    dedupe = False
    items: list[stock_files.FileItem] = []
    total = 0
    while (field := await reader.next()) is not None:
        if field.name == "dedupe":
            dedupe = (await field.text()).strip() in ("1", "true", "on")
            continue
        if field.name != "file" or not field.filename:
            continue
        buf = bytearray()
        while chunk := await field.read_chunk(256 * 1024):
            total += len(chunk)
            if total > limit:
                raise BadRequest(f"Tổng dung lượng upload tối đa {settings.max_upload_mb}MB")
            buf.extend(chunk)
        try:
            items.extend(await asyncio.to_thread(stock_files.items_from_upload, field.filename, bytes(buf)))
        except stock_files.StockFileError as exc:
            raise BadRequest(f"{files.safe_display_name(field.filename)}: {exc}") from exc
    if not items:
        raise BadRequest("Không có file nào để nhập")
    skipped = 0
    if dedupe:  # trùng theo nội dung file (khác tên vẫn tính là trùng)
        seen: set[bytes] = set()
        unique = [i for i in items if not (i.data in seen or seen.add(i.data))]
        skipped = len(items) - len(unique)
        items = unique
    contents = [stock_files.encode(i.name, i.data) for i in items]
    if len(contents) > MAX_STOCK_LINES:
        raise BadRequest(f"Tối đa {MAX_STOCK_LINES} item mỗi lần")
    async with _session(request) as session:
        repo = CatalogRepo(session)
        p = await repo.get_product(int(request.match_info["id"]))
        if p is None:
            raise web.HTTPNotFound()
        await repo.add_stock(p.id, contents)
        await session.commit()
        return web.json_response(
            {
                "added": len(contents),
                "skipped": skipped,
                "names": [i.name for i in items[:20]],
                "stock": await repo.stock_count(p.id),
            }
        )


@routes.get("/api/admin/stock/{id:\\d+}/download")
async def download_stock_item(request: web.Request) -> web.Response:
    async with _session(request) as session:
        item = await session.get(StockItem, int(request.match_info["id"]))
    if item is None:
        raise web.HTTPNotFound()
    f = stock_files.decode(item.content)
    name, data = (f.name, f.data) if f else (f"item-{item.id}.txt", (item.content + "\n").encode())
    return web.Response(
        body=data,
        content_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
        },
    )


@routes.delete("/api/admin/products/{id:\\d+}/stock")
async def clear_stock(request: web.Request) -> web.Response:
    async with _session(request) as session:
        removed = await CatalogRepo(session).clear_available_stock(int(request.match_info["id"]))
        await session.commit()
    return web.json_response({"removed": removed})


@routes.delete("/api/admin/stock/{id:\\d+}")
async def delete_stock_item(request: web.Request) -> web.Response:
    async with _session(request) as session:
        item = await session.get(StockItem, int(request.match_info["id"]))
        if item is None or item.status != StockStatus.AVAILABLE:
            raise BadRequest("Chỉ xóa được hàng chưa bán")
        await session.delete(item)
        await session.commit()
    return web.json_response({"ok": True})


# ---------------- orders ----------------


@routes.get("/api/admin/orders")
async def list_orders(request: web.Request) -> web.Response:
    page = _page(request)
    async with _session(request) as session:
        stmt = select(Order)
        if status := request.query.get("status"):
            try:
                stmt = stmt.where(Order.status == OrderStatus(status))
            except ValueError as exc:
                raise BadRequest("Trạng thái không hợp lệ") from exc
        if q := request.query.get("q", "").strip():
            conds = [Order.code.ilike(f"%{q}%"), Order.product_name.ilike(f"%{q}%")]
            if q.isdigit():
                conds.append(Order.user_id == int(q))
            stmt = stmt.where(or_(*conds))
        total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (
            await session.execute(stmt.order_by(Order.id.desc()).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE))
        ).scalars()
        return web.json_response(_paged([order_json(o) for o in rows], total, page))


@routes.get("/api/admin/orders/{id:\\d+}")
async def get_order(request: web.Request) -> web.Response:
    async with _session(request) as session:
        order = await OrderRepo(session).get(int(request.match_info["id"]))
        if order is None:
            raise web.HTTPNotFound()
        data = order_json(order)
        data["items"] = [stock_files.label(c) for c in await order_service.delivered_contents(session, order)]
    return web.json_response(data)


@routes.post("/api/admin/orders/{id:\\d+}/deliver")
async def deliver_order(request: web.Request) -> web.Response:
    data = await _body(request)
    content = _str(data, "content", max_len=20_000)
    async with _session(request) as session:
        order = await order_service.complete_manual_order(session, int(request.match_info["id"]), content)
    await request.app[NOTIFIER_KEY].to_user(
        order.user_id,
        f"✅ Đơn <code>{order.code}</code> đã được giao!\n\n<code>{esc(content[:3500])}</code>\n\n"
        "Xem lại trong mục 📦 Đơn hàng.",
    )
    return web.json_response(order_json(order))


@routes.post("/api/admin/orders/{id:\\d+}/cancel")
async def cancel_order(request: web.Request) -> web.Response:
    data = await _body(request)
    reason = _str(data, "reason", max_len=256, required=False) or "Admin hủy đơn"
    async with _session(request) as session:
        result = await order_service.cancel_order(session, int(request.match_info["id"]), reason)
    await request.app[NOTIFIER_KEY].to_user(result.order.user_id, cancel_notice(result.order, result.refunded, reason))
    data = order_json(result.order)
    data["refunded"] = result.refunded
    return web.json_response(data)


# ---------------- users ----------------


@routes.get("/api/admin/users")
async def list_users(request: web.Request) -> web.Response:
    page = _page(request)
    async with _session(request) as session:
        stmt = select(User)
        if q := request.query.get("q", "").strip():
            conds = [User.username.ilike(f"%{q.lstrip('@')}%"), User.full_name.ilike(f"%{q}%")]
            if q.isdigit():
                conds.append(User.id == int(q))
            stmt = stmt.where(or_(*conds))
        if request.query.get("banned") == "1":
            stmt = stmt.where(User.is_banned.is_(True))
        sort = User.balance.desc() if request.query.get("sort") == "balance" else User.created_at.desc()
        total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (await session.execute(stmt.order_by(sort).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE))).scalars()
        return web.json_response(_paged([user_json(u) for u in rows], total, page))


@routes.get("/api/admin/users/{id:\\d+}")
async def get_user(request: web.Request) -> web.Response:
    user_id = int(request.match_info["id"])
    async with _session(request) as session:
        user = await session.get(User, user_id)
        if user is None:
            raise web.HTTPNotFound()
        data = user_json(user)
        data["orders"] = [order_json(o) for o in await OrderRepo(session).list_by_user(user_id, limit=20)]
        data["transactions"] = [tx_json(t) for t in await wallet.recent_transactions(session, user_id, limit=30)]
        data["referrals"] = await UserRepo(session).count_referrals(user_id)
        spent = await session.execute(
            select(func.coalesce(func.sum(Order.total), 0)).where(
                Order.user_id == user_id, Order.status.in_([OrderStatus.COMPLETED, OrderStatus.PENDING])
            )
        )
        data["total_spent"] = int(spent.scalar_one())
    return web.json_response(data)


@routes.post("/api/admin/users/{id:\\d+}/balance")
async def adjust_balance(request: web.Request) -> web.Response:
    data = await _body(request)
    amount = _int(data, "amount")
    if amount == 0:
        raise BadRequest("Số tiền phải khác 0")
    note = _str(data, "note", max_len=200, required=False) or f"Web admin {request['admin_id']}"
    user_id = int(request.match_info["id"])
    async with _session(request) as session:
        try:
            tx = await wallet.change_balance(
                session, user_id, amount, TransactionType.ADMIN_ADJUST, ref=f"admin:{request['admin_id']}", note=note
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise
    sign = "+" if amount > 0 else ""
    await request.app[NOTIFIER_KEY].to_user(
        user_id,
        f"💰 Số dư của bạn được điều chỉnh {sign}{money(amount)}.\nSố dư mới: <b>{money(tx.balance_after)}</b>",
    )
    return web.json_response({"balance": tx.balance_after})


@routes.post("/api/admin/users/{id:\\d+}/ban")
async def ban_user(request: web.Request) -> web.Response:
    data = await _body(request)
    user_id = int(request.match_info["id"])
    banned = bool(data.get("banned"))
    if banned and user_id in _settings(request).admin_ids:
        raise BadRequest("Không thể khóa admin")
    async with _session(request) as session:
        if not await UserRepo(session).set_banned(user_id, banned):
            raise web.HTTPNotFound()
        await session.commit()
    return web.json_response({"is_banned": banned})


# ---------------- money ----------------


@routes.get("/api/admin/payments")
async def list_payments(request: web.Request) -> web.Response:
    page = _page(request)
    async with _session(request) as session:
        stmt = select(Payment)
        if status := request.query.get("status"):
            try:
                stmt = stmt.where(Payment.status == PaymentStatus(status))
            except ValueError as exc:
                raise BadRequest("Trạng thái không hợp lệ") from exc
        total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (
            await session.execute(stmt.order_by(Payment.id.desc()).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE))
        ).scalars()
        return web.json_response(_paged([payment_json(p) for p in rows], total, page))


@routes.post("/api/admin/payments/{id:\\d+}/assign")
async def assign(request: web.Request) -> web.Response:
    data = await _body(request)
    user_id = _int(data, "user_id")
    async with _session(request) as session:
        if await session.get(User, user_id) is None:
            raise BadRequest("User không tồn tại")
        result = await assign_payment(
            session, int(request.match_info["id"]), user_id, referral_percent=_settings(request).referral_percent
        )
    await notify_credit(request.app[NOTIFIER_KEY], result)
    return web.json_response(payment_json(result.payment))


@routes.get("/api/admin/transactions")
async def list_transactions(request: web.Request) -> web.Response:
    page = _page(request)
    async with _session(request) as session:
        stmt = select(Transaction)
        if t := request.query.get("type"):
            try:
                stmt = stmt.where(Transaction.type == TransactionType(t))
            except ValueError as exc:
                raise BadRequest("Loại giao dịch không hợp lệ") from exc
        if (uid := request.query.get("user_id", "")).isdigit():
            stmt = stmt.where(Transaction.user_id == int(uid))
        total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (
            await session.execute(stmt.order_by(Transaction.id.desc()).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE))
        ).scalars()
        return web.json_response(_paged([tx_json(t) for t in rows], total, page))


@routes.get("/api/admin/money/overview")
async def money_overview(request: web.Request) -> web.Response:
    tz = _settings(request).tz
    today = datetime.now(tz).date()
    async with _session(request) as session:
        s = await reports.summary(session, today - timedelta(days=29), today, tz)
        held = (await session.execute(select(func.coalesce(func.sum(User.balance), 0)))).scalar_one()
        unmatched = await session.execute(
            select(func.count(Payment.id), func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.status == PaymentStatus.PENDING
            )
        )
        u_count, u_sum = unmatched.one()
    return web.json_response(
        {
            "balance_held": int(held),
            "topup_30d": s.topup,
            "revenue_30d": s.revenue,
            "by_type_30d": s.by_tx_type,
            "unmatched_count": u_count,
            "unmatched_amount": int(u_sum),
            "series": [{"day": d.day.isoformat(), "topup": d.topup} for d in s.days],
        }
    )


# ---------------- coupons ----------------


@routes.get("/api/admin/coupons")
async def list_coupons(request: web.Request) -> web.Response:
    async with _session(request) as session:
        rows = (await session.execute(select(Coupon).order_by(Coupon.id.desc()))).scalars()
        return web.json_response([coupon_json(c) for c in rows])


@routes.post("/api/admin/coupons")
async def create_coupon(request: web.Request) -> web.Response:
    data = await _body(request)
    code = _str(data, "code", max_len=32).upper()
    max_uses = _int(data, "max_uses", default=0, min_value=0) or None
    expires = _parse_dt(data["expires_at"], "expires_at") if data.get("expires_at") else None
    async with _session(request) as session:
        if (await session.execute(select(Coupon.id).where(Coupon.code == code))).first():
            raise BadRequest("Mã đã tồn tại")
        coupon = await coupon_service.create_coupon(session, code, _int(data, "percent"), max_uses, expires)
        await session.commit()
        return web.json_response(coupon_json(coupon), status=201)


@routes.patch("/api/admin/coupons/{id:\\d+}")
async def update_coupon(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        coupon = await session.get(Coupon, int(request.match_info["id"]))
        if coupon is None:
            raise web.HTTPNotFound()
        if "is_active" in data:
            coupon.is_active = bool(data["is_active"])
        await session.commit()
        return web.json_response(coupon_json(coupon))


@routes.delete("/api/admin/coupons/{id:\\d+}")
async def delete_coupon(request: web.Request) -> web.Response:
    async with _session(request) as session:
        coupon = await session.get(Coupon, int(request.match_info["id"]))
        if coupon is None:
            raise web.HTTPNotFound()
        await session.delete(coupon)
        await session.commit()
    return web.json_response({"ok": True})


# ---------------- events ----------------


def _event_fields(e: Event, data: dict) -> None:
    try:
        e.type = EventType(data.get("type", e.type.value if e.type else ""))
    except ValueError as exc:
        raise BadRequest("type phải là sale hoặc topup_bonus") from exc
    e.name = _str(data, "name", max_len=128) if "name" in data or not e.name else e.name
    if "percent" in data or e.percent is None:
        e.percent = _int(data, "percent")
    if "starts_at" in data or e.starts_at is None:
        e.starts_at = _parse_dt(data.get("starts_at"), "starts_at")
    if "ends_at" in data or e.ends_at is None:
        e.ends_at = _parse_dt(data.get("ends_at"), "ends_at")
    if "category_id" in data:
        e.category_id = int(data["category_id"]) if data["category_id"] else None
    if e.type == EventType.TOPUP_BONUS:
        e.category_id = None
    if "is_active" in data:
        e.is_active = bool(data["is_active"])
    starts = e.starts_at if e.starts_at.tzinfo else e.starts_at.replace(tzinfo=UTC)
    ends = e.ends_at if e.ends_at.tzinfo else e.ends_at.replace(tzinfo=UTC)
    events_service.validate_event(e.type, e.percent, starts, ends)


@routes.get("/api/admin/events")
async def list_events(request: web.Request) -> web.Response:
    async with _session(request) as session:
        rows = (await session.execute(select(Event).order_by(Event.starts_at.desc()))).scalars()
        return web.json_response([event_json(e) for e in rows])


@routes.post("/api/admin/events")
async def create_event(request: web.Request) -> web.Response:
    data = await _body(request)
    event = Event(is_active=bool(data.get("is_active", True)))
    _event_fields(event, data)
    async with _session(request) as session:
        if event.category_id and await session.get(Category, event.category_id) is None:
            raise BadRequest("Danh mục không tồn tại")
        session.add(event)
        await session.commit()
        return web.json_response(event_json(event), status=201)


@routes.patch("/api/admin/events/{id:\\d+}")
async def update_event(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        event = await session.get(Event, int(request.match_info["id"]))
        if event is None:
            raise web.HTTPNotFound()
        _event_fields(event, data)
        await session.commit()
        return web.json_response(event_json(event))


@routes.delete("/api/admin/events/{id:\\d+}")
async def delete_event(request: web.Request) -> web.Response:
    async with _session(request) as session:
        event = await session.get(Event, int(request.match_info["id"]))
        if event is None:
            raise web.HTTPNotFound()
        await session.delete(event)
        await session.commit()
    return web.json_response({"ok": True})


@routes.post("/api/admin/events/{id:\\d+}/announce")
async def announce_event(request: web.Request) -> web.Response:
    async with _session(request) as session:
        event = await session.get(Event, int(request.match_info["id"]))
        if event is None:
            raise web.HTTPNotFound()
        tz = _settings(request).tz
        ends = (event.ends_at if event.ends_at.tzinfo else event.ends_at.replace(tzinfo=UTC)).astimezone(tz)
        if event.type == EventType.SALE:
            scope = "toàn shop"
            if event.category_id:
                cat = await session.get(Category, event.category_id)
                scope = f"danh mục {esc(cat.name)}" if cat else scope
            text = f"🔥 <b>{esc(event.name)}</b>\nGiảm <b>{event.percent}%</b> {scope}!"
        else:
            text = f"🎉 <b>{esc(event.name)}</b>\nNạp tiền tặng thêm <b>{event.percent}%</b>!"
        text += f"\n⏰ Đến {ends.strftime('%H:%M %d/%m/%Y')}"
    return await _start_broadcast(request, text)


# ---------------- mini game ----------------


@routes.get("/api/admin/game")
async def game_overview(request: web.Request) -> web.Response:
    tz = _settings(request).tz
    today = datetime.now(tz).date()
    lo, _ = reports.local_day_bounds(today - timedelta(days=6), today, tz)
    async with _session(request) as session:
        config = await game.get_config(session)
        prizes = await game.list_prizes(session)
        recent = (await session.execute(select(GameSpin).order_by(GameSpin.id.desc()).limit(30))).scalars()
        stats = await session.execute(
            select(
                func.count(GameSpin.id),
                func.coalesce(func.sum(GameSpin.cost), 0),
                func.coalesce(func.sum(GameSpin.amount), 0),
            ).where(GameSpin.created_at >= lo)
        )
        count, cost, paid = stats.one()
    return web.json_response(
        {
            "config": config,
            "prizes": [prize_json(p) for p in prizes],
            "recent": [
                {
                    "id": s.id,
                    "user_id": s.user_id,
                    "prize_label": s.prize_label,
                    "cost": s.cost,
                    "amount": s.amount,
                    "created_at": _iso(s.created_at),
                }
                for s in recent
            ],
            "week": {"spins": count, "collected": int(cost), "paid_out": int(paid)},
        }
    )


@routes.put("/api/admin/game/config")
async def game_config(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        config = await game.update_config(
            session,
            enabled=bool(data.get("enabled")),
            spins_per_day=_int(data, "spins_per_day", default=1),
            cost=_int(data, "cost", default=0),
        )
    return web.json_response(config)


def _prize_fields(p: GamePrize, data: dict, *, creating: bool) -> None:
    if creating or "label" in data:
        p.label = _str(data, "label", max_len=64)
    if creating or "amount" in data:
        p.amount = _int(data, "amount", default=0, min_value=0)
    if creating or "weight" in data:
        p.weight = _int(data, "weight", default=1, min_value=0)
    if "is_active" in data:
        p.is_active = bool(data["is_active"])


@routes.post("/api/admin/game/prizes")
async def create_prize(request: web.Request) -> web.Response:
    data = await _body(request)
    prize = GamePrize(is_active=True)
    _prize_fields(prize, data, creating=True)
    async with _session(request) as session:
        session.add(prize)
        await session.commit()
        return web.json_response(prize_json(prize), status=201)


@routes.patch("/api/admin/game/prizes/{id:\\d+}")
async def update_prize(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        prize = await session.get(GamePrize, int(request.match_info["id"]))
        if prize is None:
            raise web.HTTPNotFound()
        _prize_fields(prize, data, creating=False)
        await session.commit()
        return web.json_response(prize_json(prize))


@routes.delete("/api/admin/game/prizes/{id:\\d+}")
async def delete_prize(request: web.Request) -> web.Response:
    async with _session(request) as session:
        prize = await session.get(GamePrize, int(request.match_info["id"]))
        if prize is None:
            raise web.HTTPNotFound()
        await session.delete(prize)
        await session.commit()
    return web.json_response({"ok": True})


# ---------------- reports ----------------


def _range(request: web.Request) -> tuple[date, date]:
    today = datetime.now(_settings(request).tz).date()
    end = _parse_date(request.query.get("to"), today)
    start = _parse_date(request.query.get("from"), end - timedelta(days=29))
    return start, end


@routes.get("/api/admin/reports/summary")
async def report_summary(request: web.Request) -> web.Response:
    start, end = _range(request)
    async with _session(request) as session:
        s = await reports.summary(session, start, end, _settings(request).tz)
    return web.json_response(
        {
            "from": s.start.isoformat(),
            "to": s.end.isoformat(),
            "orders": s.orders,
            "revenue": s.revenue,
            "discount": s.discount,
            "topup": s.topup,
            "new_users": s.new_users,
            "cancelled": s.cancelled,
            "aov": s.revenue // s.orders if s.orders else 0,
            "days": [
                {
                    "day": d.day.isoformat(),
                    "orders": d.orders,
                    "revenue": d.revenue,
                    "topup": d.topup,
                    "new_users": d.new_users,
                }
                for d in s.days
            ],
            "top_products": s.top_products,
            "by_tx_type": s.by_tx_type,
        }
    )


@routes.get("/api/admin/reports/{kind:orders|transactions}.csv")
async def report_csv(request: web.Request) -> web.Response:
    start, end = _range(request)
    kind = request.match_info["kind"]
    async with _session(request) as session:
        fn = reports.orders_csv if kind == "orders" else reports.transactions_csv
        body = await fn(session, start, end, _settings(request).tz)
    return web.Response(
        text=body,
        content_type="text/csv",
        charset="utf-8",
        headers={"Content-Disposition": f'attachment; filename="{kind}_{start}_{end}.csv"'},
    )


# ---------------- broadcast ----------------


async def _start_broadcast(request: web.Request, text: str, *, user_ids: list[int] | None = None) -> web.Response:
    notifier = request.app[NOTIFIER_KEY]
    if user_ids is None:
        async with _session(request) as session:
            user_ids = [uid async for uid in UserRepo(session).iter_active_ids()]

    async def run() -> None:
        sent = 0
        for uid in user_ids:
            if await notifier.to_user(uid, text):
                sent += 1
            await asyncio.sleep(0.05)
        logger.info("Web broadcast: {}/{} sent", sent, len(user_ids))
        await notifier.to_admins(f"📣 Thông báo từ web đã gửi: {sent}/{len(user_ids)}")

    task = asyncio.create_task(run())
    _background.add(task)
    task.add_done_callback(_background.discard)
    return web.json_response({"queued": len(user_ids)})


@routes.post("/api/admin/broadcast")
async def broadcast(request: web.Request) -> web.Response:
    data = await _body(request)
    return await _start_broadcast(request, esc(_str(data, "text", max_len=3500)))


# ---------------- bảo hành ----------------


def claim_json(c: WarrantyClaim, order: Order | None = None, user: User | None = None) -> dict:
    data = {
        "id": c.id,
        "order_id": c.order_id,
        "user_id": c.user_id,
        "reason": c.reason,
        "has_photo": bool(c.photo_file_id),
        "status": c.status.value,
        "resolution": c.resolution,
        "refund_amount": c.refund_amount,
        "resolved_by": c.resolved_by,
        "created_at": _iso(c.created_at),
        "resolved_at": _iso(c.resolved_at),
    }
    if order is not None:
        data["order"] = order_json(order)
    if user is not None:
        data["user"] = {"id": user.id, "username": user.username, "full_name": user.full_name}
    return data


@routes.get("/api/admin/warranty")
async def list_claims(request: web.Request) -> web.Response:
    page = _page(request)
    async with _session(request) as session:
        stmt = (
            select(WarrantyClaim, Order, User)
            .join(Order, Order.id == WarrantyClaim.order_id)
            .join(User, User.id == WarrantyClaim.user_id)
        )
        if status := request.query.get("status"):
            try:
                stmt = stmt.where(WarrantyClaim.status == ClaimStatus(status))
            except ValueError as exc:
                raise BadRequest("Trạng thái không hợp lệ") from exc
        if q := request.query.get("q", "").strip():
            conds = [Order.code.ilike(f"%{q}%"), Order.product_name.ilike(f"%{q}%")]
            if q.isdigit():
                conds += [WarrantyClaim.user_id == int(q), WarrantyClaim.id == int(q)]
            stmt = stmt.where(or_(*conds))
        total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = await session.execute(
            stmt.order_by(WarrantyClaim.id.desc()).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE)
        )
        items = [claim_json(c, o, u) for c, o, u in rows.all()]
        open_count = await warranty.count_open(session)
    data = _paged(items, total, page)
    data["open"] = open_count
    return web.json_response(data)


@routes.get("/api/admin/warranty/{id:\\d+}")
async def get_claim(request: web.Request) -> web.Response:
    async with _session(request) as session:
        claim = await session.get(WarrantyClaim, int(request.match_info["id"]))
        if claim is None:
            raise web.HTTPNotFound()
        order = await session.get(Order, claim.order_id)
        user = await session.get(User, claim.user_id)
        data = claim_json(claim, order, user)
        data["order"]["items"] = [stock_files.label(c) for c in await order_service.delivered_contents(session, order)]
        data["refunded_total"] = await warranty.refunded_total(session, order.id)
        stock = await CatalogRepo(session).stock_count(order.product_id) if order.product_id else 0
        data["stock_available"] = stock
        data["history"] = [claim_json(c) for c in await warranty.claims_of_order(session, order.id) if c.id != claim.id]
    return web.json_response(data)


@routes.get("/api/admin/warranty/{id:\\d+}/photo")
async def claim_photo(request: web.Request) -> web.StreamResponse:
    """Ảnh khách gửi (tải qua Bot API rồi trả về cho trình duyệt)."""
    async with _session(request) as session:
        claim = await session.get(WarrantyClaim, int(request.match_info["id"]))
    if claim is None or not claim.photo_file_id:
        raise web.HTTPNotFound()
    bot = request.app[NOTIFIER_KEY].bot
    try:
        buf = await bot.download(claim.photo_file_id)
    except Exception as exc:  # noqa: BLE001
        raise web.HTTPBadGateway(text="Không tải được ảnh từ Telegram") from exc
    return web.Response(body=buf.read(), content_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


async def _notify_claim(request: web.Request, user_id: int, text: str) -> None:
    await request.app[NOTIFIER_KEY].to_user(user_id, text)


@routes.post("/api/admin/warranty/{id:\\d+}/replace")
async def claim_replace(request: web.Request) -> web.Response:
    data = await _body(request)
    settings = _settings(request)
    async with _session(request) as session:
        result = await warranty.resolve_replace(
            session,
            int(request.match_info["id"]),
            request["admin_id"],
            quantity=_int(data, "quantity", default=0, min_value=0),
            content=_str(data, "content", max_len=20_000, required=False),
            note=_str(data, "note", max_len=500, required=False),
        )
        claim_data = claim_json(result.claim)
    await _notify_claim(
        request, result.order.user_id, bot_texts.WARRANTY_REPLACED.format(id=result.claim.id, code=result.order.code)
    )
    try:
        await send_items(
            request.app[NOTIFIER_KEY].bot,
            result.order.user_id,
            result.order.code,
            result.contents,
            settings.delivery_inline_limit,
        )
    except Exception as exc:  # noqa: BLE001 — khách vẫn tải lại trong Đơn hàng
        logger.warning("Không gửi được hàng bảo hành #{}: {}", result.claim.id, exc)
    return web.json_response(claim_data)


@routes.post("/api/admin/warranty/{id:\\d+}/refund")
async def claim_refund(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        claim, order, balance = await warranty.resolve_refund(
            session,
            int(request.match_info["id"]),
            request["admin_id"],
            _int(data, "amount", min_value=1),
            _str(data, "note", max_len=500, required=False),
        )
        claim_data = claim_json(claim)
    await _notify_claim(
        request,
        order.user_id,
        bot_texts.WARRANTY_REFUNDED.format(
            id=claim.id, code=order.code, amount=money(claim.refund_amount), balance=money(balance)
        ),
    )
    return web.json_response(claim_data)


@routes.post("/api/admin/warranty/{id:\\d+}/reject")
async def claim_reject(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        claim, order = await warranty.reject(
            session, int(request.match_info["id"]), request["admin_id"], _str(data, "note", max_len=500, required=False)
        )
        claim_data = claim_json(claim)
    await _notify_claim(
        request,
        order.user_id,
        bot_texts.WARRANTY_REJECTED.format(id=claim.id, code=order.code, note=esc(claim.resolution)),
    )
    return web.json_response(claim_data)


# ---------------- thưởng: điểm danh & giới thiệu ----------------


@routes.get("/api/admin/rewards")
async def rewards_overview(request: web.Request) -> web.Response:
    settings = _settings(request)
    tz = settings.tz
    async with _session(request) as session:
        ck_cfg = await checkin.get_config(session)
        ck_stats = await checkin.stats(session, tz)
        rf_cfg = await referral.get_config(session, settings.referral_percent)
        top = await referral.top_referrers(session)
        referred = (
            await session.execute(select(func.count(User.id)).where(User.referrer_id.is_not(None)))
        ).scalar_one()
        since = datetime.now(UTC) - timedelta(days=30)
        paid_30d = (
            await session.execute(
                select(func.coalesce(func.sum(Transaction.amount), 0)).where(
                    Transaction.type == TransactionType.REFERRAL, Transaction.created_at >= since
                )
            )
        ).scalar_one()
    return web.json_response(
        {
            "checkin": {"config": ck_cfg, "stats": ck_stats},
            "referral": {"config": rf_cfg, "referred": referred, "paid_30d": int(paid_30d), "top": top},
        }
    )


@routes.put("/api/admin/rewards/checkin")
async def rewards_checkin(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        cfg = await checkin.update_config(
            session,
            enabled=bool(data.get("enabled")),
            base=_int(data, "base", default=0, min_value=0),
            step=_int(data, "step", default=0, min_value=0),
            max_streak=_int(data, "max_streak", default=7, min_value=1),
            require_deposit=bool(data.get("require_deposit")),
        )
    return web.json_response(cfg)


@routes.put("/api/admin/rewards/referral")
async def rewards_referral(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        cfg = await referral.update_config(
            session,
            enabled=bool(data.get("enabled")),
            percent=_int(data, "percent", default=0, min_value=0),
            basis=str(data.get("basis") or referral.BASIS_PURCHASE),
            window_days=_int(data, "window_days", default=90, min_value=0),
            min_amount=_int(data, "min_amount", default=0, min_value=0),
            welcome_percent=_int(data, "welcome_percent", default=0, min_value=0),
            welcome_days=_int(data, "welcome_days", default=30, min_value=1),
        )
    return web.json_response(cfg)


# ---------------- giao diện menu bot ----------------


@routes.get("/api/admin/shop-layout")
async def get_shop_layout(request: web.Request) -> web.Response:
    async with _session(request) as session:
        return web.json_response(await shop_layout.get_layout(session))


@routes.put("/api/admin/shop-layout")
async def put_shop_layout(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        cfg = await shop_layout.update_layout(
            session,
            category_columns=_int(data, "category_columns", default=3, min_value=1),
            order=str(data.get("order") or "categories_first"),
            show_stock=bool(data.get("show_stock", True)),
        )
    return web.json_response(cfg)
