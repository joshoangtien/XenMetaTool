"""API web admin cho Binance Pay USDT: cấu hình (bật/tắt, Pay ID, tỷ giá), trạng thái đọc, hóa đơn gần đây."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from app.modules.shop.api.common import _body, _int, _iso, _notifier, _session, _settings, router, rt
from app.modules.shop.bot import crypto_flow
from app.modules.shop.db.models import CryptoInvoice
from app.modules.shop.services import crypto_pay

binance = router("shop.money")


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


async def _state(request: Request) -> dict:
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


@binance.get("/binance")
async def get_binance(request: Request) -> Response:
    return JSONResponse(await _state(request))


@binance.put("/binance")
async def put_binance(request: Request) -> Response:
    data = await _body(request)
    async with _session(request) as session:
        await crypto_pay.update_config(
            session,
            enabled=bool(data.get("enabled")),
            pay_id=str(data.get("pay_id") or ""),
            rate=_int(data, "rate", min_value=1),
        )
    return JSONResponse(await _state(request))


@binance.post("/binance/poll")
async def poll_binance(request: Request) -> Response:
    """Đọc lịch sử Binance Pay ngay (không chờ lượt tự động)."""
    new = await crypto_flow.poll_once(rt(request).sessionmaker, _settings(request), _notifier(request))
    state = await _state(request)
    state["new"] = new
    return JSONResponse(state)
