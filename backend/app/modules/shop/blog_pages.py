"""Dựng HTML trang blog public (dùng chung cho route FastAPI và route aiohttp cũ). Không phụ thuộc web framework.

Trang không chạy JavaScript (CSP script-src 'none'); HTML bài viết dựng lại từ JSON qua whitelist (services/blog.py).
"""

from __future__ import annotations

import hashlib
import hmac
import time
from datetime import datetime
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

from app.modules.shop.config import Settings
from app.modules.shop.db.models import Post
from app.modules.shop.services import blog

TEMPLATES = Path(__file__).parent / "web" / "templates"
NOT_FOUND_HTML = (TEMPLATES / "404.html").read_text(encoding="utf-8")

_CSP = (
    "default-src 'none'; img-src 'self' https: data:; style-src 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; form-action 'self'; base-uri 'none'; frame-ancestors 'self'"
)
_FONTS = (
    "https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:ital,wght@0,400;0,600;0,700;1,400"
    "&family=JetBrains+Mono:wght@500;600&family=Space+Grotesk:wght@500;700&display=swap"
)
_UNLOCK_TTL = 30 * 24 * 3600
_MAX_ATTEMPTS = 8
_ATTEMPT_WINDOW = 10 * 60
_attempts: dict[tuple[str, int], list[float]] = {}


def _absolute(settings: Settings, url: str | None) -> str | None:
    if not url:
        return None
    return settings.web_base_url + url if url.startswith("/") else url


def _date(settings: Settings, dt: datetime | None) -> str:
    if dt is None:
        return ""
    return dt.astimezone(ZoneInfo(settings.timezone)).strftime("%d/%m/%Y")


def _too_many_attempts(ip: str, post_id: int) -> bool:
    now = time.monotonic()
    key = (ip, post_id)
    recent = [t for t in _attempts.get(key, []) if now - t < _ATTEMPT_WINDOW]
    _attempts[key] = recent
    if len(_attempts) > 10_000:  # chặn phình bộ nhớ
        _attempts.clear()
    return len(recent) >= _MAX_ATTEMPTS


def _record_attempt(ip: str, post_id: int) -> None:
    _attempts.setdefault((ip, post_id), []).append(time.monotonic())


def signing_key(settings: Settings) -> bytes:
    if settings.web_secret_key:
        return settings.web_secret_key.get_secret_value().encode()
    return hashlib.sha256(b"web-admin:" + settings.stock_encryption_key.get_secret_value().encode()).digest()


def _secret(settings: Settings) -> str:
    return signing_key(settings).hex()


def unlock_ok(cookie: str, settings: Settings, post: Post) -> bool:
    """Cookie mở khóa bài có mật khẩu còn hợp lệ (gắn với hash mật khẩu hiện tại)."""
    if not post.password_hash:
        return True
    expected = blog.unlock_token(_secret(settings), post.id, post.password_hash)
    return bool(cookie) and hmac.compare_digest(cookie, expected)


def html_headers(*, noindex: bool = False, frame_same_origin: bool = False) -> dict[str, str]:
    headers = {
        "Content-Security-Policy": _CSP,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Cache-Control": "no-store" if noindex else "public, max-age=60",
        "X-Frame-Options": "SAMEORIGIN" if frame_same_origin else "DENY",
    }
    if noindex:
        headers["X-Robots-Tag"] = "noindex, nofollow"
    return headers


MEDIA_HEADERS = {
    "Cache-Control": "public, max-age=31536000, immutable",  # tên file = hash nội dung
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
}
MEDIA_TYPES = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}


_CSS = (TEMPLATES / "blog.css").read_text(encoding="utf-8")


def _page(settings: Settings, *, title: str, body: str, meta: str = "", ribbon: str = "") -> str:
    blog_title = escape(settings.blog_title)
    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
{meta}
<meta name="theme-color" content="#07080b">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{_FONTS}" rel="stylesheet">
<style>{_CSS}</style>
</head>
<body>
{ribbon}
<div class="blob b1" aria-hidden="true"></div><div class="blob b2" aria-hidden="true"></div>
<header class="top"><a class="brand" href="/blog"><i aria-hidden="true">✦</i>{blog_title}</a></header>
<main class="wrap">{body}</main>
</body>
</html>"""


def _meta(settings: Settings, *, title: str, description: str, url: str, image: str | None, noindex: bool) -> str:
    tags = [
        f'<meta name="description" content="{escape(description)}">',
        f'<link rel="canonical" href="{escape(url)}">',
        '<meta property="og:type" content="article">',
        f'<meta property="og:title" content="{escape(title)}">',
        f'<meta property="og:description" content="{escape(description)}">',
        f'<meta property="og:url" content="{escape(url)}">',
        f'<meta property="og:site_name" content="{escape(settings.blog_title)}">',
        f'<meta name="twitter:card" content="{"summary_large_image" if image else "summary"}">',
    ]
    if image:
        tags.append(f'<meta property="og:image" content="{escape(image)}">')
    if noindex:
        tags.append('<meta name="robots" content="noindex, nofollow">')
    return "\n".join(tags)


def render_post_page(settings: Settings, post: Post, *, preview: bool = False) -> str:
    r = blog.render(post.content)
    title = post.title.strip() or "Không có tiêu đề"
    summary = post.summary.strip() or blog.excerpt(r.summary_text)
    cover = post.cover_url or None
    date = _date(settings, post.published_at or post.updated_at)
    minutes = blog.reading_minutes(r.word_count)
    toc = ""
    if len(r.headings) >= 3:
        items = "".join(
            f'<li class="l{min(level, 3)}"><a href="#{hid}">{escape(text)}</a></li>' for level, hid, text in r.headings
        )
        toc = f'<nav class="toc" aria-label="Mục lục"><p>Mục lục</p><ol>{items}</ol></nav>'
    body = f"""<article class="post">
<header class="post-head">
<p class="eyebrow"><b>{escape(date)}</b><span>· {minutes} phút đọc</span></p>
<h1>{escape(title)}</h1>
{f'<p class="sum">{escape(post.summary.strip())}</p>' if post.summary.strip() else ""}
</header>
{f'<figure class="cover"><img src="{escape(cover)}" alt=""></figure>' if cover else ""}
{toc}
<div class="prose">{r.html or '<p class="empty">Bài viết chưa có nội dung.</p>'}</div>
<footer class="foot"><a href="/blog">← Tất cả bài viết</a><span>{escape(settings.blog_title)}</span></footer>
</article>"""
    url = f"{settings.web_base_url}/blog/{post.slug}"
    noindex = preview or not post.is_listed or bool(post.password_hash)
    image = _absolute(settings, cover or r.first_image)
    meta = _meta(settings, title=title, description=summary, url=url, image=image, noindex=noindex)
    ribbon = ""
    if preview:
        state = "Công khai" if post.is_public else "Riêng tư — người ngoài chưa xem được"
        lock = " · có mật khẩu" if post.password_hash else ""
        ribbon = f'<div class="ribbon">Bản xem trước · {escape(state)}{lock}</div>'
    return _page(settings, title=f"{title} · {settings.blog_title}", body=body, meta=meta, ribbon=ribbon)


def render_lock_page(settings: Settings, post: Post, *, error: str = "") -> str:
    title = post.title.strip() or "Bài viết"
    err = f'<p class="err" role="alert">{escape(error)}</p>' if error else ""
    body = f"""<section class="lock">
<div class="ico" aria-hidden="true">🔒</div>
<h1>{escape(title)}</h1>
<p>Bài viết này được bảo vệ. Nhập mật khẩu để xem.</p>
<form method="post" action="/blog/{escape(post.slug)}">
<label class="sr" for="pw">Mật khẩu</label>
<input id="pw" name="password" type="password" autocomplete="current-password" required autofocus
 placeholder="Mật khẩu">
<button class="btn" type="submit">Mở khóa →</button>
</form>
{err}
</section>"""
    url = f"{settings.web_base_url}/blog/{post.slug}"
    meta = _meta(
        settings, title=title, description="🔒 Bài viết được bảo vệ bằng mật khẩu", url=url, image=None, noindex=True
    )
    return _page(settings, title=f"🔒 {title} · {settings.blog_title}", body=body, meta=meta)


def render_index(settings: Settings, posts: list[Post]) -> str:
    cards = []
    for p in posts:
        r = blog.render(p.content)
        locked = bool(p.password_hash)
        summary = "🔒 Bài viết có mật khẩu" if locked else (p.summary.strip() or blog.excerpt(r.summary_text, 160))
        cover = None if locked else (p.cover_url or r.first_image)
        initial = escape((p.title.strip() or "?")[0].upper())
        cv = f'<img src="{escape(cover)}" alt="" loading="lazy">' if cover else f"<span>{initial}</span>"
        date = _date(settings, p.published_at or p.updated_at)
        cards.append(
            f'<a class="card" href="/blog/{escape(p.slug)}"><div class="cv">{cv}</div><div class="bd">'
            f"<h2>{'🔒 ' if locked else ''}{escape(p.title.strip() or 'Không có tiêu đề')}</h2>"
            f'<p>{escape(summary)}</p><div class="meta">{escape(date)} · '
            f"{blog.reading_minutes(p.word_count)} phút đọc</div></div></a>"
        )
    grid = f'<div class="grid">{"".join(cards)}</div>' if cards else '<p class="empty">Chưa có bài viết nào.</p>'
    body = f"""<section class="hero"><p class="eyebrow"><b>●</b><span>{len(posts)} bài viết</span></p>
<h1>{escape(settings.blog_title)}</h1></section>{grid}"""
    url = f"{settings.web_base_url}/blog"
    meta = _meta(
        settings,
        title=settings.blog_title,
        description=f"Bài viết từ {settings.blog_title}",
        url=url,
        image=None,
        noindex=False,
    )
    return _page(settings, title=settings.blog_title, body=body, meta=meta)


# ---------------- routes ----------------
