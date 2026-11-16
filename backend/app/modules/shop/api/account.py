"""Liên kết tài khoản XenMeta ↔ Telegram của shop. Mọi người dùng đã đăng nhập tự quản lý liên kết của mình
(không cần quyền shop.*)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from loguru import logger

from app.modules.auth.principal import Principal, get_principal
from app.modules.shop.api.common import ShopRoute, _attach_runtime, _iso, _notifier, _session
from app.modules.shop.services import xenmeta

account = APIRouter(prefix="/shop", route_class=ShopRoute, dependencies=[Depends(_attach_runtime)])

_bot_username: str | None = None


async def bot_username(request: Request) -> str | None:
    """@username của bot (hỏi Telegram 1 lần rồi nhớ). Không gọi được thì None — giao diện hiện lệnh /start."""
    global _bot_username
    if _bot_username is None:
        bot = getattr(_notifier(request), "bot", None)
        if bot is not None:
            try:
                _bot_username = (await bot.me()).username
            except Exception as exc:  # noqa: BLE001
                logger.warning("Không lấy được username bot: {}", exc)
    return _bot_username


@account.get("/account-link")
async def get_link(request: Request, principal: Principal = Depends(get_principal)) -> Response:
    async with _session(request) as session:
        customer = await xenmeta.linked_customer(session, principal.user_id)
    return JSONResponse(
        {
            "linked": customer is not None,
            "telegram": (
                {"id": customer.id, "username": customer.username, "full_name": customer.full_name}
                if customer
                else None
            ),
            "bot_username": await bot_username(request),
        }
    )


@account.post("/account-link")
async def start_link(request: Request, principal: Principal = Depends(get_principal)) -> Response:
    """Tạo mã liên kết 1 lần → deep link mở bot. Bot nhận /start link_<mã> thì gắn tài khoản."""
    async with _session(request) as session:
        token, expires = await xenmeta.create_link_token(session, principal.user_id)
    username = await bot_username(request)
    payload = f"{xenmeta.LINK_PREFIX}{token}"
    return JSONResponse(
        {
            "url": f"https://t.me/{username}?start={payload}" if username else None,
            "command": f"/start {payload}",
            "expires_at": _iso(expires),
        },
        status_code=201,
    )


@account.delete("/account-link")
async def remove_link(request: Request, principal: Principal = Depends(get_principal)) -> Response:
    async with _session(request) as session:
        removed = await xenmeta.unlink(session, xenmeta_user_id=principal.user_id)
    return JSONResponse({"ok": True, "removed": removed})
