"""Bản FastAPI (/api/shop) của các test web trong tests/shop/test_blog.py."""

import pytest
from aiohttp import FormData

from tests.shop.api.helpers import H, login

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def doc(*blocks):
    return {"type": "doc", "content": list(blocks)}


def para(*inline):
    return {"type": "paragraph", "content": list(inline)}


def txt(text, *marks):
    node = {"type": "text", "text": text}
    if marks:
        node["marks"] = list(marks)
    return node


async def test_blog_flow(client):
    await login(client)
    resp = await client.post("/api/shop/posts", json={"title": "Hướng dẫn mua hàng"}, headers=H)
    post = await resp.json()
    assert resp.status == 201 and post["slug"] == "huong-dan-mua-hang" and not post["is_public"]
    pid = post["id"]

    # ảnh: chỉ nhận ảnh thật
    form = FormData()
    form.add_field("file", PNG, filename="x.png")
    url = (await (await client.post("/api/shop/posts/images", data=form, headers=H)).json())["url"]
    assert url.startswith("/media/") and url.endswith(".png")
    bad = FormData()
    bad.add_field("file", b"<svg onload=alert(1)>", filename="x.svg")
    resp = await client.post("/api/shop/posts/images", data=bad, headers=H)
    assert resp.status == 400
    img = await client.get(url)
    assert img.status == 200 and img.headers["Content-Type"] == "image/png" and await img.read() == PNG

    content = doc(para(txt("Xin chào các bạn")), {"type": "image", "attrs": {"src": url, "alt": "ảnh"}})
    body = {"title": "Hướng dẫn mua hàng v2", "content": content}
    resp = await client.patch(f"/api/shop/posts/{pid}", json=body, headers=H)
    data = await resp.json()
    assert data["slug"] == "huong-dan-mua-hang-v2" and data["word_count"] == 4 and data["thumb"] == url

    # riêng tư: người ngoài 404 (trang 404 chung), admin xem trước qua API (token) để hiển thị trong iframe
    preview = await client.get(f"/api/shop/posts/{pid}/preview")
    assert preview.status == 200 and "Bản xem trước" in await preview.text()
    assert preview.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert (await client.anon_get(f"/api/shop/posts/{pid}/preview")).status == 401
    resp = await client.anon_get("/blog/huong-dan-mua-hang-v2")
    assert resp.status == 404 and "404" in await resp.text()
    assert "Hướng dẫn" not in await (await client.anon_get("/blog")).text()

    # public
    resp = await client.patch(f"/api/shop/posts/{pid}", json={"is_public": True})
    published = await resp.json()
    assert published["published_at"]
    # đã public: đổi tiêu đề không đổi link
    await client.patch(f"/api/shop/posts/{pid}", json={"title": "Tiêu đề mới"})
    resp = await client.anon_get("/blog/huong-dan-mua-hang-v2")
    page = await resp.text()
    assert resp.status == 200 and "Tiêu đề mới" in page and "Xin chào các bạn" in page
    assert "default-src 'none'" in resp.headers["Content-Security-Policy"]
    assert 'property="og:image"' in page and "noindex" not in page
    assert "Tiêu đề mới" in await (await client.anon_get("/blog")).text()

    # mật khẩu
    resp = await client.patch(f"/api/shop/posts/{pid}", json={"password": "12"})
    assert resp.status == 400
    resp = await client.patch(f"/api/shop/posts/{pid}", json={"password": "matkhau1", "is_listed": False})
    assert (await resp.json())["has_password"] is True
    locked = await client.anon_get("/blog/huong-dan-mua-hang-v2")
    body = await locked.text()
    assert "Nhập mật khẩu" in body and "Xin chào các bạn" not in body and url not in body
    assert "Tiêu đề mới" not in await (await client.anon_get("/blog")).text()  # ẩn khỏi danh sách
    resp = await client.post("/blog/huong-dan-mua-hang-v2", data={"password": "sai"}, allow_redirects=False)
    assert resp.status == 401 and "không đúng" in await resp.text()
    resp = await client.post("/blog/huong-dan-mua-hang-v2", data={"password": "matkhau1"}, allow_redirects=False)
    assert resp.status == 303
    opened = await client.anon_get("/blog/huong-dan-mua-hang-v2")
    assert "Xin chào các bạn" in await opened.text() and opened.headers["Cache-Control"] == "private, no-store"

    # đổi mật khẩu -> cookie cũ hết hiệu lực
    old_cookies = dict(client.http.cookies)
    await client.patch(f"/api/shop/posts/{pid}", json={"password": "khac1234"})
    client.clear_cookies()
    for k, v in old_cookies.items():
        client.http.cookies.set(k, v)
    assert "Nhập mật khẩu" in await (await client.anon_get("/blog/huong-dan-mua-hang-v2")).text()

    # khóa sau nhiều lần sai
    for _ in range(8):
        await client.post("/blog/huong-dan-mua-hang-v2", data={"password": "x"})
    resp = await client.post("/blog/huong-dan-mua-hang-v2", data={"password": "khac1234"}, allow_redirects=False)
    assert resp.status == 429

    listing = await (await client.get("/api/shop/posts")).json()
    assert listing[0]["views"] >= 2
    assert (await client.delete(f"/api/shop/posts/{pid}")).status == 200
    client.clear_cookies()
    assert (await client.anon_get("/blog/huong-dan-mua-hang-v2")).status == 404


async def test_slug_conflict(client):
    await login(client)
    a = await (await client.post("/api/shop/posts", json={"title": "Trùng"}, headers=H)).json()
    b = await (await client.post("/api/shop/posts", json={"title": "Trùng"}, headers=H)).json()
    assert a["slug"] == "trung" and b["slug"] == "trung-2"
    resp = await client.patch(f"/api/shop/posts/{b['id']}", json={"slug": "trung"}, headers=H)
    assert resp.status == 400 and "đã được bài khác dùng" in (await resp.json())["detail"]
    resp = await client.patch(f"/api/shop/posts/{b['id']}", json={"slug": "Đường Dẫn Mới"}, headers=H)
    assert (await resp.json())["slug"] == "duong-dan-moi"


@pytest.mark.parametrize("bad", [{"content": "x"}, {"content": {"type": "p"}}, {"cover_url": "javascript:x"}])
async def test_rejects_bad_input(client, bad):
    await login(client)
    p = await (await client.post("/api/shop/posts", json={}, headers=H)).json()
    assert p["slug"].startswith("bai-viet-")
    resp = await client.patch(f"/api/shop/posts/{p['id']}", json=bad, headers=H)
    assert resp.status == 400
