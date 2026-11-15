"""API quản lý blog cho web admin (/api/admin/posts...). Đã qua admin_api_guard + api_errors."""

from __future__ import annotations

import asyncio
import json
import secrets
from datetime import UTC, datetime

from aiohttp import web
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import Post
from app.modules.shop.services import blog
from app.modules.shop.web.admin_api import BadRequest, _body, _iso, _session, _settings, _str

routes = web.RouteTableDef()
MAX_CONTENT_BYTES = 2 * 1024 * 1024


def post_json(p: Post, *, full: bool = False) -> dict:
    r = blog.render(p.content)
    data = {
        "id": p.id,
        "title": p.title,
        "slug": p.slug,
        "summary": p.summary,
        "excerpt": p.summary.strip() or blog.excerpt(r.summary_text, 160),
        "cover_url": p.cover_url,
        "thumb": p.cover_url or r.first_image,
        "is_public": p.is_public,
        "is_listed": p.is_listed,
        "has_password": bool(p.password_hash),
        "views": p.views,
        "word_count": p.word_count,
        "reading_minutes": blog.reading_minutes(p.word_count),
        "published_at": _iso(p.published_at),
        "updated_at": _iso(p.updated_at),
        "created_at": _iso(p.created_at),
        "path": f"/blog/{p.slug}",
    }
    if full:
        data["content"] = p.content
    return data


async def _unique_slug(session: AsyncSession, base: str, exclude_id: int | None = None) -> str:
    base = (base or "bai-viet")[:100].rstrip("-") or "bai-viet"
    slug, n = base, 2
    while True:
        stmt = select(func.count()).select_from(Post).where(Post.slug == slug)
        if exclude_id is not None:
            stmt = stmt.where(Post.id != exclude_id)
        if not await session.scalar(stmt):
            return slug
        slug, n = f"{base}-{n}", n + 1


async def _get(session: AsyncSession, request: web.Request) -> Post:
    post = await session.get(Post, int(request.match_info["id"]))
    if post is None:
        raise web.HTTPNotFound()
    return post


@routes.get("/api/admin/posts")
async def list_posts(request: web.Request) -> web.Response:
    async with _session(request) as session:
        posts = (await session.execute(select(Post).order_by(Post.updated_at.desc(), Post.id.desc()))).scalars()
        return web.json_response([post_json(p) for p in posts])


@routes.post("/api/admin/posts")
async def create_post(request: web.Request) -> web.Response:
    data = await _body(request)
    title = _str(data, "title", max_len=200, required=False)
    async with _session(request) as session:
        slug = await _unique_slug(session, blog.slugify(title) or f"bai-viet-{secrets.token_hex(3)}")
        post = Post(title=title, slug=slug, content=blog.empty_doc(), updated_at=datetime.now(UTC))
        session.add(post)
        await session.commit()
        return web.json_response(post_json(post, full=True), status=201)


@routes.get("/api/admin/posts/{id:\\d+}")
async def get_post(request: web.Request) -> web.Response:
    async with _session(request) as session:
        return web.json_response(post_json(await _get(session, request), full=True))


@routes.patch("/api/admin/posts/{id:\\d+}")
async def update_post(request: web.Request) -> web.Response:  # noqa: C901 — mỗi trường 1 nhánh
    data = await _body(request)
    async with _session(request) as session:
        post = await _get(session, request)
        if "title" in data:
            post.title = _str(data, "title", max_len=200, required=False)
            # Bài chưa từng public: slug đi theo tiêu đề (trừ khi admin tự đặt slug trong cùng request)
            if post.published_at is None and "slug" not in data:
                post.slug = await _unique_slug(session, blog.slugify(post.title) or post.slug, post.id)
        if "content" in data:
            content = data["content"]
            if not isinstance(content, dict) or content.get("type") != "doc":
                raise BadRequest("Nội dung không hợp lệ")
            if len(json.dumps(content, ensure_ascii=False).encode()) > MAX_CONTENT_BYTES:
                raise BadRequest("Bài viết quá dài (tối đa ~2MB)")
            post.content = content
            post.word_count = blog.render(content).word_count
        if "summary" in data:
            post.summary = _str(data, "summary", max_len=300, required=False)
        if "cover_url" in data:
            cover = data["cover_url"]
            if cover in (None, ""):
                post.cover_url = None
            elif blog.safe_url(cover, image=True) and len(cover) <= 300:
                post.cover_url = cover.strip()
            else:
                raise BadRequest("Ảnh bìa phải là ảnh đã upload hoặc link https")
        if "slug" in data:
            slug = blog.slugify(str(data["slug"] or ""), 120)
            if not slug:
                raise BadRequest("Đường dẫn không hợp lệ (chỉ chữ thường không dấu, số và dấu -)")
            if await _unique_slug(session, slug, post.id) != slug:
                raise BadRequest(f"Đường dẫn /blog/{slug} đã được bài khác dùng")
            post.slug = slug
        if "is_public" in data:
            post.is_public = bool(data["is_public"])
            if post.is_public and post.published_at is None:
                post.published_at = datetime.now(UTC)
        if "is_listed" in data:
            post.is_listed = bool(data["is_listed"])
        if "password" in data:
            password = data["password"]
            if password in (None, ""):
                post.password_hash = None
            else:
                password = str(password)
                if not 4 <= len(password) <= 128:
                    raise BadRequest("Mật khẩu từ 4 đến 128 ký tự")
                post.password_hash = await asyncio.to_thread(blog.hash_password, password)
        post.updated_at = datetime.now(UTC)
        await session.commit()
        return web.json_response(post_json(post, full="content" not in data))


@routes.delete("/api/admin/posts/{id:\\d+}")
async def delete_post(request: web.Request) -> web.Response:
    async with _session(request) as session:
        post = await _get(session, request)
        await session.delete(post)
        await session.commit()
    return web.json_response({"ok": True})


@routes.post("/api/admin/posts/images")
async def upload_image(request: web.Request) -> web.Response:
    """Upload ảnh cho bài viết (multipart, field 'file'). Trả về {url: "/media/<hash>.<ext>"}."""
    try:
        reader = await request.multipart()
        field = await reader.next()
    except Exception as exc:  # noqa: BLE001
        raise BadRequest("Cần gửi multipart/form-data có field 'file'") from exc
    while field is not None and field.name != "file":
        field = await reader.next()
    if field is None:
        raise BadRequest("Thiếu file")
    buf = bytearray()
    while chunk := await field.read_chunk(256 * 1024):
        buf.extend(chunk)
        if len(buf) > blog.MAX_IMAGE_BYTES:
            raise BadRequest("Ảnh tối đa 10MB")
    url = await asyncio.to_thread(blog.save_image, _settings(request), bytes(buf))
    return web.json_response({"url": url})
