"""Đăng nhập trang admin bằng link một lần (gửi qua bot /web hoặc CLI) + cookie phiên ký HMAC."""

import base64
import hashlib
import hmac
import json
import secrets
import time
from collections.abc import Awaitable, Callable

from aiohttp import web

from app.modules.shop.config import Settings

SESSION_COOKIE = "admin_session"
LOGIN_TTL = 10 * 60
SESSION_TTL = 7 * 24 * 3600
CSRF_HEADER = "X-Admin-Request"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def signing_key(settings: Settings) -> bytes:
    if settings.web_secret_key:
        return settings.web_secret_key.get_secret_value().encode()
    # Suy ra từ khóa kho để không bắt buộc thêm cấu hình
    return hashlib.sha256(b"web-admin:" + settings.stock_encryption_key.get_secret_value().encode()).digest()


def sign(payload: dict, key: bytes) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(key, body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify(token: str, key: bytes, typ: str) -> dict | None:
    try:
        body, sig = token.split(".", 1)
        expected = _b64(hmac.new(key, body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError):
        return None
    if payload.get("typ") != typ or payload.get("exp", 0) < time.time():
        return None
    return payload


def make_login_link(settings: Settings, admin_id: int) -> str:
    token = sign(
        {"typ": "login", "sub": admin_id, "exp": int(time.time()) + LOGIN_TTL, "nonce": secrets.token_urlsafe(12)},
        signing_key(settings),
    )
    return f"{settings.web_base_url}/admin/login?token={token}"


class NonceStore:
    """Chống dùng lại link đăng nhập (một process)."""

    def __init__(self) -> None:
        self._used: dict[str, float] = {}

    def use(self, nonce: str, exp: float) -> bool:
        now = time.time()
        self._used = {n: e for n, e in self._used.items() if e > now}
        if nonce in self._used:
            return False
        self._used[nonce] = exp
        return True


SETTINGS_KEY = web.AppKey("auth_settings", Settings)
NONCES_KEY = web.AppKey("auth_nonces", NonceStore)


async def login(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    payload = verify(request.query.get("token", ""), signing_key(settings), "login")
    if (
        payload is None
        or payload.get("sub") not in settings.admin_ids
        or not request.app[NONCES_KEY].use(payload.get("nonce", ""), payload["exp"])
    ):
        # Link sai/hết hạn/đã dùng: trả 404 y như đường dẫn không tồn tại, không gợi ý gì
        raise web.HTTPNotFound()
    session_token = sign(
        {"typ": "session", "sub": payload["sub"], "exp": int(time.time()) + SESSION_TTL}, signing_key(settings)
    )
    resp = web.HTTPFound("/admin/")
    resp.set_cookie(
        SESSION_COOKIE,
        session_token,
        max_age=SESSION_TTL,
        httponly=True,
        secure=settings.web_base_url.startswith("https://"),
        samesite="Lax",
        path="/",
    )
    raise resp


async def logout(request: web.Request) -> web.Response:
    resp = web.json_response({"ok": True})
    resp.del_cookie(SESSION_COOKIE, path="/")
    return resp


def current_admin(request: web.Request) -> int | None:
    settings = request.app[SETTINGS_KEY]
    payload = verify(request.cookies.get(SESSION_COOKIE, ""), signing_key(settings), "session")
    if payload is None or payload.get("sub") not in settings.admin_ids:
        return None
    return int(payload["sub"])


def is_admin_path(path: str) -> bool:
    return path in ("/admin", "/api/admin") or path.startswith(("/admin/", "/api/admin/"))


@web.middleware
async def admin_api_guard(
    request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
) -> web.StreamResponse:
    """Chưa đăng nhập thì MỌI đường dẫn admin (trang, JS/CSS, API) đều 404 — giống hệt đường dẫn không tồn tại,
    không để lộ có trang quản trị. Chỉ /admin/login được đi qua (link sai cũng 404)."""
    if is_admin_path(request.path) and request.path != "/admin/login":
        admin_id = current_admin(request)
        if admin_id is None:
            raise web.HTTPNotFound()
        # Chống CSRF: request ghi phải có header tùy chỉnh (form/link từ site khác không gửi được)
        if (
            request.path.startswith("/api/")
            and request.method not in ("GET", "HEAD", "OPTIONS")
            and request.headers.get(CSRF_HEADER) != "1"
        ):
            return web.json_response({"error": "Thiếu header bảo mật"}, status=403)
        request["admin_id"] = admin_id
    return await handler(request)
