"""API web admin cho Binance Pay USDT: cấu hình (bật/tắt, Pay ID, tỷ giá), trạng thái đọc, hóa đơn gần đây."""

from __future__ import annotations

from aiohttp import web

from app.modules.shop.bot import crypto_flow
from app.modules.shop.db.models import CryptoInvoice
from app.modules.shop.services import crypto_pay
from app.modules.shop.web.admin_api import NOTIFIER_KEY, SESSIONMAKER_KEY, _body, _int, _iso, _session, _settings

routes = web.RouteTableDef()


def invoice_json(i: CryptoInvoice) -> dict:
    return {
        "id": i.id,
        "code": i.code,
        "user_id": i.user_id,
        "order_id": i.order_id,
        "purpose": i.purpose,
        "usdt": crypto_pay.fmt_usdt(i.usdt_cents),
        "paid_usdt": crypto_pay.fmt_usdt(i.paid_cents) if i.paid_cents is not None else None,
        "rate": i.rate,
        "amount_vnd": i.amount_vnd,
        "status": i.status,
        "expires_at": _iso(i.expires_at),
        "paid_at": _iso(i.paid_at),
        "created_at": _iso(i.created_at),
        "txn_id": i.txn_id,
    }


async def _state(request: web.Request) -> dict:
    settings = _settings(request)
    async with _session(request) as session:
        cfg = await crypto_pay.get_config(session)
        invoices = await crypto_pay.recent_invoices(session, 20)
        return {
            "enabled": cfg["enabled"],
            "pay_id": cfg["pay_id"],
            "rate": cfg["rate"],
            "keys_configured": settings.binance_keys_configured,
            "ready": crypto_pay.is_ready(settings, cfg),
            "poll_seconds": settings.binance_poll_seconds,
            "status": dict(crypto_flow.STATUS),
            "invoices": [invoice_json(i) for i in invoices],
        }


@routes.get("/api/admin/binance")
async def get_binance(request: web.Request) -> web.Response:
    return web.json_response(await _state(request))


@routes.put("/api/admin/binance")
async def put_binance(request: web.Request) -> web.Response:
    data = await _body(request)
    async with _session(request) as session:
        await crypto_pay.update_config(
            session,
            enabled=bool(data.get("enabled")),
            pay_id=str(data.get("pay_id") or ""),
            rate=_int(data, "rate", min_value=1),
        )
    return web.json_response(await _state(request))


@routes.post("/api/admin/binance/poll")
async def poll_binance(request: web.Request) -> web.Response:
    """Đọc lịch sử Binance Pay ngay (không chờ lượt tự động)."""
    new = await crypto_flow.poll_once(request.app[SESSIONMAKER_KEY], _settings(request), request.app[NOTIFIER_KEY])
    state = await _state(request)
    state["new"] = new
    return web.json_response(state)
