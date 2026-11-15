import hashlib
from pathlib import Path

from aiohttp import web
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.shop.config import Settings
from app.modules.shop.services.notification import Notifier
from app.modules.shop.services.payment import PaymentProvider
from app.modules.shop.web import admin_api, auth, binance_admin, blog_admin
from app.modules.shop.web import blog as blog_pages
from app.modules.shop.web.notfound import not_found_page
from app.modules.shop.web.payments import NOTIFIER_KEY, PROVIDERS_KEY, SESSIONMAKER_KEY, SETTINGS_KEY, payment_webhook

STATIC_DIR = Path(__file__).parent / "static"

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
}


async def health(request: web.Request) -> web.Response:
    try:
        async with request.app[SESSIONMAKER_KEY]() as session:
            await session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        return web.json_response({"status": "error", "db": False}, status=503)
    return web.json_response({"status": "ok", "db": True})


ASSETS_DIR = STATIC_DIR / "assets"
ASSET_VERSION_KEY = web.AppKey("asset_version", str)
INDEX_HTML_KEY = web.AppKey("index_html", str)


def compute_asset_version() -> str:
    """Hash nội dung toàn bộ JS/CSS: code đổi -> URL đổi -> trình duyệt/Cloudflare không thể trộn bản cũ và mới."""
    digest = hashlib.sha256()
    for path in sorted(ASSETS_DIR.rglob("*")):
        if path.is_file() and "vendor" not in path.parts:
            digest.update(str(path.relative_to(ASSETS_DIR)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


def render_index(version: str) -> str:
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    prefix = f"/admin/assets/v/{version}/"
    return html.replace('href="/admin/assets/app.css"', f'href="{prefix}app.css"').replace(
        'src="/admin/assets/js/main.js"', f'src="{prefix}js/main.js"'
    )


async def admin_index(request: web.Request) -> web.Response:
    return web.Response(
        text=request.app[INDEX_HTML_KEY], content_type="text/html", headers={"Cache-Control": "no-store"}
    )


async def versioned_asset(request: web.Request) -> web.StreamResponse:
    """/admin/assets/v/<version>/<file>: mọi import tương đối (./core.js, ./pages/...) đều nằm dưới
    cùng tiền tố phiên bản nên luôn khớp nhau. Bản cũ còn trong cache chỉ dùng được với HTML cũ."""
    # HTML cũ hỏi phiên bản cũ -> vẫn trả file hiện tại nhưng không cho cache lâu
    immutable = request.match_info["ver"] == request.app[ASSET_VERSION_KEY]
    target = (ASSETS_DIR / request.match_info["tail"]).resolve()
    if not target.is_relative_to(ASSETS_DIR.resolve()) or not target.is_file():
        raise web.HTTPNotFound()
    cache = "public, max-age=31536000, immutable" if immutable else "no-cache"
    return web.FileResponse(target, headers={"Cache-Control": cache})


async def admin_redirect(request: web.Request) -> web.Response:
    raise web.HTTPFound("/admin/")


@web.middleware
async def security_headers(request: web.Request, handler) -> web.StreamResponse:
    resp = await handler(request)
    if request.path.startswith(("/admin", "/api/")):
        for key, value in _SECURITY_HEADERS.items():
            resp.headers.setdefault(key, value)
    if request.path.startswith("/admin/assets/v/"):
        pass  # versioned_asset tự đặt Cache-Control
    elif request.path.startswith("/admin/assets/vendor/"):
        # Tên file đã kèm phiên bản (three-0.170.0...) -> cache lâu dài
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif request.path.startswith(("/admin", "/api/")):
        # Luôn hỏi lại server (ETag -> 304 nếu không đổi). Cloudflare cũng không cache các file này,
        # tránh trường hợp cập nhật code mà trình duyệt/CDN vẫn chạy JS cũ.
        resp.headers.setdefault("Cache-Control", "no-cache")
    return resp


def create_app(
    settings: Settings,
    sessionmaker: async_sessionmaker[AsyncSession],
    notifier: Notifier,
    providers: dict[str, PaymentProvider],
) -> web.Application:
    app = web.Application(
        # not_found_page ngoài cùng: mọi 404 (kể cả admin khi chưa đăng nhập) trả cùng 1 trang
        middlewares=[not_found_page, security_headers, admin_api.api_errors, auth.admin_api_guard],
        client_max_size=8 * 1024 * 1024,  # nhập hàng số lượng lớn
    )
    app[SETTINGS_KEY] = settings
    app[SESSIONMAKER_KEY] = sessionmaker
    app[NOTIFIER_KEY] = notifier
    app[PROVIDERS_KEY] = providers
    app[auth.SETTINGS_KEY] = settings
    app[auth.NONCES_KEY] = auth.NonceStore()
    app[admin_api.SETTINGS_KEY] = settings
    app[admin_api.SESSIONMAKER_KEY] = sessionmaker
    app[admin_api.NOTIFIER_KEY] = notifier
    app[ASSET_VERSION_KEY] = compute_asset_version()
    app[INDEX_HTML_KEY] = render_index(app[ASSET_VERSION_KEY])

    app.router.add_get("/health", health)
    app.router.add_post("/webhook/payment/{provider}", payment_webhook)

    # Trang quản trị web
    app.router.add_get("/admin", admin_redirect)
    app.router.add_get("/admin/", admin_index)
    app.router.add_get("/admin/login", auth.login)
    app.router.add_post("/api/admin/logout", auth.logout)
    app.router.add_get("/admin/assets/v/{ver}/{tail:.+}", versioned_asset)
    app.router.add_static("/admin/assets", ASSETS_DIR, append_version=False)
    app.router.add_get("/admin/blog/preview/{id:\\d+}", blog_pages.admin_preview)
    app.router.add_routes(admin_api.routes)
    app.router.add_routes(blog_admin.routes)
    app.router.add_routes(binance_admin.routes)

    # Blog public
    app.router.add_routes(blog_pages.routes)
    return app
