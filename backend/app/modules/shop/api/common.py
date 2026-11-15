"""Hạ tầng chung cho API shop (FastAPI): router theo quyền, chuyển lỗi nghiệp vụ, helper đọc body/phân trang.

JSON trả về giữ nguyên định dạng của API aiohttp cũ (/api/admin/*) để giao diện chuyển sang dễ dàng.
Lỗi theo định dạng XenMeta: {"detail": "...", "code": "..."}.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Coroutine
from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.principal import Principal, require_permission
from app.modules.shop.config import Settings
from app.modules.shop.runtime import ShopRuntime, get_runtime
from app.modules.shop.services.errors import ServiceError
from app.modules.shop.services.notification import Notifier

PAGE_SIZE = 20

#: quyền của module shop (gán cho vai trò trong Cài đặt → Vai trò)
PERMISSIONS = {
    "shop.view": "Xem tổng quan, báo cáo shop",
    "shop.catalog": "Quản lý danh mục, sản phẩm, kho hàng",
    "shop.orders": "Xử lý đơn hàng, bảo hành",
    "shop.customers": "Xem/khóa khách, cộng trừ số dư",
    "shop.money": "Nạp tiền, đối soát, Binance Pay",
    "shop.marketing": "Sự kiện, mini game, điểm danh/giới thiệu, mã giảm giá, thông báo hàng loạt",
    "shop.blog": "Viết và chia sẻ bài blog",
}


class BadRequest(Exception):
    pass


class ShopRoute(APIRoute):
    """Lỗi nghiệp vụ (BadRequest / ServiceError của shop) -> 400 với thông báo cho người dùng."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def wrapped(request: Request) -> Response:
            try:
                return await handler(request)
            except (BadRequest, ServiceError) as exc:
                return JSONResponse({"detail": str(exc), "code": "shop.invalid"}, status_code=400)

        return wrapped


def _attach_runtime(request: Request, rt: ShopRuntime = Depends(get_runtime)) -> None:
    request.state.shop = rt


def router(permission: str) -> APIRouter:
    """Router con: mọi route cần `permission` (cộng đăng nhập XenMeta do module system áp sẵn)."""
    return APIRouter(
        prefix="/shop",
        route_class=ShopRoute,
        dependencies=[Depends(require_permission(permission)), Depends(_attach_runtime)],
    )


def not_found(what: str = "Không tìm thấy") -> HTTPException:
    return HTTPException(404, what)


# ---------------- truy cập runtime ----------------


def rt(request: Request) -> ShopRuntime:
    return request.state.shop


def _session(request: Request) -> AsyncSession:
    return rt(request).session()


def _settings(request: Request) -> Settings:
    return rt(request).settings


def _notifier(request: Request) -> Notifier:
    return rt(request).notifier


def principal_of(p: Principal) -> dict:
    return {"user_id": p.user_id, "email": p.email, "name": p.name}


# ---------------- helper (giống API cũ) ----------------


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


async def _body(request: Request) -> dict:
    try:
        data = await request.json()
    except Exception as exc:  # noqa: BLE001
        raise BadRequest("Body phải là JSON") from exc
    if not isinstance(data, dict):
        raise BadRequest("Body phải là object JSON")
    return data


def _page(request: Request) -> int:
    try:
        return max(1, int(request.query_params.get("page", 1)))
    except ValueError:
        return 1


def _paged(items: list, total: int, page: int) -> dict:
    return {"items": items, "total": total, "page": page, "pages": max(1, math.ceil(total / PAGE_SIZE))}


class UploadReader:
    """Bọc UploadFile của Starlette thành API đọc theo khúc (`read_chunk`) mà services/files.py dùng."""

    def __init__(self, upload) -> None:
        self.upload = upload
        self.filename = upload.filename or ""

    async def read_chunk(self, size: int = 256 * 1024) -> bytes:
        return await self.upload.read(size)
