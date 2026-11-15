"""Trang blog public: /blog (danh sách), /blog/<slug> (bài viết, có thể khóa mật khẩu), /media/<ảnh>.

Trang không chạy JavaScript (CSP script-src 'none'); HTML bài viết được dựng lại từ JSON qua whitelist.
"""

from __future__ import annotations

import hmac

from aiohttp import web
from sqlalchemy import select, update

from app.modules.shop.blog_pages import (  # noqa: F401 — dùng lại phần dựng HTML
    _CSP,
    _UNLOCK_TTL,
    _record_attempt,
    _secret,
    _too_many_attempts,
    render_index,
    render_lock_page,
    render_post_page,
)
from app.modules.shop.config import Settings
from app.modules.shop.db.models import Post
from app.modules.shop.services import blog
from app.modules.shop.web.payments import SESSIONMAKER_KEY, SETTINGS_KEY

routes = web.RouteTableDef()


# ---------------- helpers ----------------


def _settings(request: web.Request) -> Settings:
    return request.app[SETTINGS_KEY]


def _client_ip(request: web.Request) -> str:
    return request.headers.get("CF-Connecting-IP") or request.remote or "?"


def is_unlocked(request: web.Request, post: Post) -> bool:
    if not post.password_hash:
        return True
    cookie = request.cookies.get(blog.unlock_cookie_name(post.id), "")
    expected = blog.unlock_token(_secret(_settings(request)), post.id, post.password_hash)
    return bool(cookie) and hmac.compare_digest(cookie, expected)


def _html(body: str, *, status: int = 200, noindex: bool = False, frame_same_origin: bool = False) -> web.Response:
    headers = {
        "Content-Security-Policy": _CSP,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Cache-Control": "no-store" if noindex else "public, max-age=60",
        "X-Frame-Options": "SAMEORIGIN" if frame_same_origin else "DENY",
    }
    if noindex:
        headers["X-Robots-Tag"] = "noindex, nofollow"
    return web.Response(text=body, status=status, content_type="text/html", headers=headers)


# ---------------- routes ----------------


async def _get_public(request: web.Request) -> Post:
    slug = request.match_info["slug"]
    if not blog.valid_slug(slug):
        raise web.HTTPNotFound()
    async with request.app[SESSIONMAKER_KEY]() as session:
        post = (await session.execute(select(Post).where(Post.slug == slug))).scalar_one_or_none()
    if post is None or not post.is_public:
        raise web.HTTPNotFound()
    return post


@routes.get("/blog")
async def blog_index(request: web.Request) -> web.Response:
    async with request.app[SESSIONMAKER_KEY]() as session:
        posts = list(
            (
                await session.execute(
                    select(Post)
                    .where(Post.is_public.is_(True), Post.is_listed.is_(True))
                    .order_by(Post.published_at.desc().nulls_last(), Post.id.desc())
                    .limit(200)
                )
            ).scalars()
        )
    return _html(render_index(_settings(request), posts))


@routes.get("/blog/")
async def blog_index_slash(request: web.Request) -> web.Response:
    raise web.HTTPMovedPermanently("/blog")


@routes.get("/blog/{slug}")
async def blog_post(request: web.Request) -> web.Response:
    post = await _get_public(request)
    settings = _settings(request)
    if not is_unlocked(request, post):
        return _html(render_lock_page(settings, post), noindex=True)
    async with request.app[SESSIONMAKER_KEY]() as session:
        await session.execute(update(Post).where(Post.id == post.id).values(views=Post.views + 1))
        await session.commit()
    locked_or_unlisted = bool(post.password_hash) or not post.is_listed
    resp = _html(render_post_page(settings, post), noindex=locked_or_unlisted)
    if post.password_hash:
        resp.headers["Cache-Control"] = "private, no-store"
    return resp


@routes.post("/blog/{slug}")
async def blog_unlock(request: web.Request) -> web.Response:
    post = await _get_public(request)
    settings = _settings(request)
    if not post.password_hash:
        raise web.HTTPSeeOther(f"/blog/{post.slug}")
    ip = _client_ip(request)
    if _too_many_attempts(ip, post.id):
        return _html(
            render_lock_page(settings, post, error="Sai quá nhiều lần. Thử lại sau 10 phút."), status=429, noindex=True
        )
    form = await request.post()
    password = str(form.get("password") or "")[:200]
    if not blog.check_password(password, post.password_hash):
        _record_attempt(ip, post.id)
        return _html(render_lock_page(settings, post, error="Mật khẩu không đúng."), status=401, noindex=True)
    resp = web.HTTPSeeOther(f"/blog/{post.slug}")
    resp.set_cookie(
        blog.unlock_cookie_name(post.id),
        blog.unlock_token(_secret(settings), post.id, post.password_hash),
        max_age=_UNLOCK_TTL,
        httponly=True,
        secure=settings.web_base_url.startswith("https://"),
        samesite="Lax",
        path="/blog",
    )
    raise resp


@routes.get("/media/{name}")
async def media(request: web.Request) -> web.StreamResponse:
    path = blog.media_path(_settings(request), request.match_info["name"])
    if path is None or not path.is_file():
        raise web.HTTPNotFound()
    ctype = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}[path.suffix[1:]]
    return web.FileResponse(
        path,
        headers={
            "Content-Type": ctype,
            "Cache-Control": "public, max-age=31536000, immutable",  # tên file = hash nội dung
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
        },
    )


async def admin_preview(request: web.Request) -> web.Response:
    """/admin/blog/preview/<id>: đã qua admin_api_guard (chưa đăng nhập -> 404). Xem được cả bài riêng tư."""
    async with request.app[SESSIONMAKER_KEY]() as session:
        post = await session.get(Post, int(request.match_info["id"]))
    if post is None:
        raise web.HTTPNotFound()
    return _html(render_post_page(_settings(request), post, preview=True), noindex=True, frame_same_origin=True)
