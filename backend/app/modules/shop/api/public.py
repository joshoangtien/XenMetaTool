"""Route public của shop (không cần đăng nhập).

- POST /api/shop/webhook/payment/{provider}: cổng thanh toán báo tiền về (SePay: header Authorization: Apikey …).
- /blog, /blog/{slug}, /media/{name}: trang blog public ở gốc domain (Module.root_router), không chạy JavaScript.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy import select, update

from app.modules.shop import blog_pages
from app.modules.shop.bot.order_flow import notify_payment_result
from app.modules.shop.db.models import Post
from app.modules.shop.runtime import ShopRuntime, get_runtime
from app.modules.shop.services import blog
from app.modules.shop.services.payment import WebhookError, build_providers
from app.modules.shop.services.payment.processing import process_payment

log = logging.getLogger("app.shop")
MAX_BODY = 64 * 1024

webhooks = APIRouter(prefix="/shop/webhook")
pages = APIRouter(include_in_schema=False)


def _not_found_page() -> HTMLResponse:
    """Trang 404 có giao diện (cùng trang với web admin cũ) thay cho JSON 404 của API."""
    return HTMLResponse(
        blog_pages.NOT_FOUND_HTML,
        status_code=404,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"},
    )


def _runtime_or_none() -> ShopRuntime | None:
    try:
        return get_runtime()
    except Exception:  # noqa: BLE001 — shop chưa cấu hình: trang public coi như không tồn tại
        return None


# ---------------- webhook thanh toán ----------------


@webhooks.post("/payment/{provider}")
async def payment_webhook(provider: str, request: Request) -> Response:
    rt = get_runtime()
    providers = build_providers(rt.settings)
    gateway = providers.get(provider)
    if gateway is None:
        return JSONResponse({"success": False, "message": "Không có cổng thanh toán này"}, status_code=404)
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY:
            return JSONResponse({"success": False, "message": "Body quá lớn"}, status_code=413)
    try:
        events = gateway.parse_webhook(request.headers, body)
    except WebhookError as exc:
        client = request.client.host if request.client else "?"
        log.warning("Webhook %s bị từ chối từ %s: %s", provider, client, exc)
        return JSONResponse({"success": False, "message": str(exc)}, status_code=exc.status)
    settings = rt.settings
    for event in events:
        async with rt.session() as session:
            result = await process_payment(
                session, event, prefix=settings.topup_prefix, referral_percent=settings.referral_percent
            )
        log.info(
            "Payment %s:%s %sđ -> %s (user=%s)",
            event.provider,
            event.txn_id,
            event.amount,
            result.status.value,
            result.user_id,
        )
        await notify_payment_result(rt.notifier, settings, result)
    return JSONResponse(gateway.success_response())


# ---------------- blog public ----------------


async def _public_post(rt: ShopRuntime, slug: str) -> Post | None:
    if not blog.valid_slug(slug):
        return None
    async with rt.session() as session:
        post = (await session.execute(select(Post).where(Post.slug == slug))).scalar_one_or_none()
    return post if post is not None and post.is_public else None


def _html(body: str, *, status: int = 200, noindex: bool = False) -> HTMLResponse:
    return HTMLResponse(body, status_code=status, headers=blog_pages.html_headers(noindex=noindex))


def _client_ip(request: Request) -> str:
    return request.headers.get("CF-Connecting-IP") or (request.client.host if request.client else "?")


@pages.get("/blog")
async def blog_index() -> Response:
    rt = _runtime_or_none()
    if rt is None:
        return _not_found_page()
    async with rt.session() as session:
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
    return _html(blog_pages.render_index(rt.settings, posts))


@pages.get("/blog/")
async def blog_index_slash() -> Response:
    return RedirectResponse("/blog", status_code=301)


@pages.get("/blog/{slug}")
async def blog_post(slug: str, request: Request) -> Response:
    rt = _runtime_or_none()
    post = await _public_post(rt, slug) if rt else None
    if post is None:
        return _not_found_page()
    cookie = request.cookies.get(blog.unlock_cookie_name(post.id), "")
    if not blog_pages.unlock_ok(cookie, rt.settings, post):
        return _html(blog_pages.render_lock_page(rt.settings, post), noindex=True)
    async with rt.session() as session:
        await session.execute(update(Post).where(Post.id == post.id).values(views=Post.views + 1))
        await session.commit()
    resp = _html(blog_pages.render_post_page(rt.settings, post), noindex=bool(post.password_hash) or not post.is_listed)
    if post.password_hash:
        resp.headers["Cache-Control"] = "private, no-store"
    return resp


@pages.post("/blog/{slug}")
async def blog_unlock(slug: str, request: Request) -> Response:
    rt = _runtime_or_none()
    post = await _public_post(rt, slug) if rt else None
    if post is None:
        return _not_found_page()
    if not post.password_hash:
        return RedirectResponse(f"/blog/{post.slug}", status_code=303)
    settings = rt.settings
    ip = _client_ip(request)
    if blog_pages._too_many_attempts(ip, post.id):
        page = blog_pages.render_lock_page(settings, post, error="Sai quá nhiều lần. Thử lại sau 10 phút.")
        return _html(page, status=429, noindex=True)
    form = await request.form()
    password = str(form.get("password") or "")[:200]
    if not blog.check_password(password, post.password_hash):
        blog_pages._record_attempt(ip, post.id)
        return _html(
            blog_pages.render_lock_page(settings, post, error="Mật khẩu không đúng."), status=401, noindex=True
        )
    resp = RedirectResponse(f"/blog/{post.slug}", status_code=303)
    resp.set_cookie(
        blog.unlock_cookie_name(post.id),
        blog.unlock_token(blog_pages._secret(settings), post.id, post.password_hash),
        max_age=blog_pages._UNLOCK_TTL,
        httponly=True,
        secure=settings.web_base_url.startswith("https://"),
        samesite="lax",
        path="/blog",
    )
    return resp


@pages.get("/media/{name}")
async def media(name: str) -> Response:
    rt = _runtime_or_none()
    path = blog.media_path(rt.settings, name) if rt else None
    if path is None or not path.is_file():
        return _not_found_page()
    return FileResponse(path, media_type=blog_pages.MEDIA_TYPES[path.suffix[1:]], headers=blog_pages.MEDIA_HEADERS)
