"""Trang 404 dùng chung cho MỌI đường dẫn không tồn tại (kể cả admin khi chưa đăng nhập).

Nội dung + header giống hệt nhau ở mọi nơi để không phân biệt được /admin với đường dẫn bất kỳ.
Tự chứa (CSS inline, không tải tài nguyên ngoài) vì JS/CSS của admin cũng bị chặn khi chưa đăng nhập.
"""

from collections.abc import Awaitable, Callable
from pathlib import Path

from aiohttp import web

from app.modules.shop.web.auth import current_admin

NOT_FOUND_HTML = (Path(__file__).parent / "templates" / "404.html").read_text(encoding="utf-8")

_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def not_found_response() -> web.Response:
    return web.Response(text=NOT_FOUND_HTML, status=404, content_type="text/html", headers=_HEADERS)


def _authed_admin_api(request: web.Request) -> bool:
    """API admin đã đăng nhập: giữ JSON 404 cho SPA (vd "không tìm thấy đơn")."""
    return request.path.startswith("/api/admin/") and current_admin(request) is not None


@web.middleware
async def not_found_page(
    request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
) -> web.StreamResponse:
    try:
        resp = await handler(request)
    except web.HTTPNotFound:
        if _authed_admin_api(request):
            return web.json_response({"error": "Không tìm thấy"}, status=404)
        return not_found_response()
    if resp.status == 404 and not _authed_admin_api(request):
        return not_found_response()
    return resp
