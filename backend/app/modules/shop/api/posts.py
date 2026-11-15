"""API quản lý blog (/api/shop/posts...), quyền shop.blog."""

from __future__ import annotations

import asyncio
import json
import secrets
from datetime import UTC, datetime

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.api.common import (
    BadRequest,
    UploadReader,
    _body,
    _iso,
    _session,
    _settings,
    _str,
    not_found,
    router,
)
from app.modules.shop.db.models import Post
from app.modules.shop.services import blog

posts = router("shop.blog")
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


async def _get(session: AsyncSession, request: Request) -> Post:
    post = await session.get(Post, int(request.path_params["id"]))
    if post is None:
        raise not_found()
    return post


@posts.get("/posts")
async def list_posts(request: Request) -> Response:
    async with _session(request) as session:
        posts = (await session.execute(select(Post).order_by(Post.updated_at.desc(), Post.id.desc()))).scalars()
        return JSONResponse([post_json(p) for p in posts])


@posts.post("/posts")
async def create_post(request: Request) -> Response:
    data = await _body(request)
    title = _str(data, "title", max_len=200, required=False)
    async with _session(request) as session:
        slug = await _unique_slug(session, blog.slugify(title) or f"bai-viet-{secrets.token_hex(3)}")
        post = Post(title=title, slug=slug, content=blog.empty_doc(), updated_at=datetime.now(UTC))
        session.add(post)
        await session.commit()
        return JSONResponse(post_json(post, full=True), status_code=201)


@posts.get("/posts/{id:int}")
async def get_post(request: Request) -> Response:
    async with _session(request) as session:
        return JSONResponse(post_json(await _get(session, request), full=True))


@posts.patch("/posts/{id:int}")
async def update_post(request: Request) -> Response:  # noqa: C901 — mỗi trường 1 nhánh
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
        return JSONResponse(post_json(post, full="content" not in data))


@posts.delete("/posts/{id:int}")
async def delete_post(request: Request) -> Response:
    async with _session(request) as session:
        post = await _get(session, request)
        await session.delete(post)
        await session.commit()
    return JSONResponse({"ok": True})


@posts.post("/posts/images")
async def upload_image(request: Request) -> Response:
    """Upload ảnh cho bài viết (multipart, field 'file'). Trả về {url: "/media/<hash>.<ext>"}."""
    try:
        form = await request.form()
    except Exception as exc:  # noqa: BLE001
        raise BadRequest("Cần gửi multipart/form-data có field 'file'") from exc
    upload = form.get("file")
    if upload is None or isinstance(upload, str):
        raise BadRequest("Thiếu file")
    field = UploadReader(upload)
    buf = bytearray()
    while chunk := await field.read_chunk(256 * 1024):
        buf.extend(chunk)
        if len(buf) > blog.MAX_IMAGE_BYTES:
            raise BadRequest("Ảnh tối đa 10MB")
    url = await asyncio.to_thread(blog.save_image, _settings(request), bytes(buf))
    return JSONResponse({"url": url})


@posts.get("/posts/{id:int}/preview")
async def preview_post(request: Request) -> Response:
    """HTML bản xem trước (kể cả bài riêng tư). Giao diện lấy bằng token rồi hiển thị trong iframe (srcdoc)."""
    from fastapi.responses import HTMLResponse

    from app.modules.shop.blog_pages import html_headers, render_post_page

    async with _session(request) as session:
        post = await _get(session, request)
    return HTMLResponse(
        render_post_page(_settings(request), post, preview=True),
        headers=html_headers(noindex=True, frame_same_origin=True),
    )
