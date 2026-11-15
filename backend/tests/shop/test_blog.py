"""Blog: render whitelist (chống XSS), slug, public/private, mật khẩu, ảnh, xem trước."""

import pytest
from aiohttp import FormData

from app.modules.shop.services import blog
from tests.shop.test_web_admin import H, login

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


def test_slugify_vietnamese():
    assert blog.slugify("Hướng dẫn Đăng ký TK Facebook 2026!") == "huong-dan-dang-ky-tk-facebook-2026"
    assert blog.slugify("   ") == ""
    assert blog.valid_slug("abc-123") and not blog.valid_slug("Abc") and not blog.valid_slug("a--b")


def test_render_whitelist_blocks_xss():
    content = doc(
        {"type": "heading", "attrs": {"level": 1}, "content": [txt("Giới thiệu")]},
        para(
            txt("<script>alert(1)</script>"),
            txt("bad", {"type": "link", "attrs": {"href": "javascript:alert(1)"}}),
            txt("ok", {"type": "link", "attrs": {"href": "https://example.com"}}, {"type": "bold"}),
            txt("hl", {"type": "highlight", "attrs": {"color": "red;background:url(x)"}}),
        ),
        {"type": "image", "attrs": {"src": "javascript:alert(1)", "alt": "x"}},
        {"type": "image", "attrs": {"src": "/media/" + "a" * 32 + ".png", "alt": '"><img onerror=1>'}},
        {"type": "codeBlock", "attrs": {"language": 'js" onclick="x'}, "content": [txt("<b>code</b>")]},
        {"type": "iframe", "attrs": {"src": "https://evil"}, "content": [para(txt("kept"))]},
        {
            "type": "taskList",
            "content": [{"type": "taskItem", "attrs": {"checked": True}, "content": [para(txt("done"))]}],
        },
    )
    r = blog.render(content)
    out = r.html
    assert "<script" not in out and "&lt;script&gt;" in out
    assert "javascript:" not in out and "onerror" not in out.replace("&quot;&gt;&lt;img onerror", "")
    rel = 'target="_blank" rel="noopener noreferrer nofollow ugc"'
    assert f'<a href="https://example.com" {rel}><strong>ok</strong>' in out
    assert "<mark>hl</mark>" in out
    assert 'alt="&quot;&gt;&lt;img onerror=1&gt;"' in out
    assert "&lt;b&gt;code&lt;/b&gt;" in out and "onclick" not in out
    assert "iframe" not in out and "<p>kept</p>" in out
    assert 'class="task done"' in out
    assert r.headings == [(1, "gioi-thieu", "Giới thiệu")] and '<h2 id="gioi-thieu"' in out
    assert r.first_image == "/media/" + "a" * 32 + ".png"
    assert "Giới thiệu" in r.text and r.word_count > 3


def test_render_survives_garbage():
    assert blog.render(None).html == ""
    assert blog.render({"type": "doc", "content": "x"}).html == ""
    deep = {"type": "doc"}
    cur = deep
    for _ in range(500):
        child = {"type": "blockquote"}
        cur["content"] = [child]
        cur = child
    blog.render(deep)  # không RecursionError


def test_password_hash():
    h = blog.hash_password("bí mật")
    assert blog.check_password("bí mật", h) and not blog.check_password("sai", h)
    assert not blog.check_password("x", None) and not blog.check_password("x", "rác")


async def test_blog_flow(client):
    await login(client)
    resp = await client.post("/api/admin/posts", json={"title": "Hướng dẫn mua hàng"}, headers=H)
    post = await resp.json()
    assert resp.status == 201 and post["slug"] == "huong-dan-mua-hang" and not post["is_public"]
    pid = post["id"]

    # ảnh: chỉ nhận ảnh thật
    form = FormData()
    form.add_field("file", PNG, filename="x.png")
    url = (await (await client.post("/api/admin/posts/images", data=form, headers=H)).json())["url"]
    assert url.startswith("/media/") and url.endswith(".png")
    bad = FormData()
    bad.add_field("file", b"<svg onload=alert(1)>", filename="x.svg")
    resp = await client.post("/api/admin/posts/images", data=bad, headers=H)
    assert resp.status == 400
    img = await client.get(url)
    assert img.status == 200 and img.headers["Content-Type"] == "image/png" and await img.read() == PNG

    content = doc(para(txt("Xin chào các bạn")), {"type": "image", "attrs": {"src": url, "alt": "ảnh"}})
    body = {"title": "Hướng dẫn mua hàng v2", "content": content}
    resp = await client.patch(f"/api/admin/posts/{pid}", json=body, headers=H)
    data = await resp.json()
    assert data["slug"] == "huong-dan-mua-hang-v2" and data["word_count"] == 4 and data["thumb"] == url

    # riêng tư: người ngoài 404 (trang 404 chung), admin xem trước được
    anon = client.session.cookie_jar
    preview = await client.get(f"/admin/blog/preview/{pid}")
    assert preview.status == 200 and "Bản xem trước" in await preview.text()
    assert preview.headers["X-Frame-Options"] == "SAMEORIGIN"
    await client.post("/api/admin/logout", headers=H)
    anon.clear()
    resp = await client.get("/blog/huong-dan-mua-hang-v2")
    assert resp.status == 404
    assert (await client.get(f"/admin/blog/preview/{pid}")).status == 404
    assert "Hướng dẫn" not in await (await client.get("/blog")).text()

    # public
    await login(client)
    resp = await client.patch(f"/api/admin/posts/{pid}", json={"is_public": True}, headers=H)
    published = await resp.json()
    assert published["published_at"]
    # đã public: đổi tiêu đề không đổi link
    await client.patch(f"/api/admin/posts/{pid}", json={"title": "Tiêu đề mới"}, headers=H)
    anon.clear()
    resp = await client.get("/blog/huong-dan-mua-hang-v2")
    page = await resp.text()
    assert resp.status == 200 and "Tiêu đề mới" in page and "Xin chào các bạn" in page
    assert "default-src 'none'" in resp.headers["Content-Security-Policy"]
    assert 'property="og:image"' in page and "noindex" not in page
    assert "Tiêu đề mới" in await (await client.get("/blog")).text()

    # mật khẩu
    await login(client)
    resp = await client.patch(f"/api/admin/posts/{pid}", json={"password": "12"}, headers=H)
    assert resp.status == 400
    resp = await client.patch(f"/api/admin/posts/{pid}", json={"password": "matkhau1", "is_listed": False}, headers=H)
    assert (await resp.json())["has_password"] is True
    anon.clear()
    locked = await client.get("/blog/huong-dan-mua-hang-v2")
    body = await locked.text()
    assert "Nhập mật khẩu" in body and "Xin chào các bạn" not in body and url not in body
    assert "Tiêu đề mới" not in await (await client.get("/blog")).text()  # ẩn khỏi danh sách
    resp = await client.post("/blog/huong-dan-mua-hang-v2", data={"password": "sai"}, allow_redirects=False)
    assert resp.status == 401 and "không đúng" in await resp.text()
    resp = await client.post("/blog/huong-dan-mua-hang-v2", data={"password": "matkhau1"}, allow_redirects=False)
    assert resp.status == 303
    opened = await client.get("/blog/huong-dan-mua-hang-v2")
    assert "Xin chào các bạn" in await opened.text() and opened.headers["Cache-Control"] == "private, no-store"

    # đổi mật khẩu -> cookie cũ hết hiệu lực
    cookies = {c.key: c.value for c in client.session.cookie_jar}
    await login(client)
    await client.patch(f"/api/admin/posts/{pid}", json={"password": "khac1234"}, headers=H)
    anon.clear()
    for k, v in cookies.items():
        if k.startswith("post_"):
            client.session.cookie_jar.update_cookies({k: v})
    assert "Nhập mật khẩu" in await (await client.get("/blog/huong-dan-mua-hang-v2")).text()

    # khóa sau nhiều lần sai
    for _ in range(8):
        await client.post("/blog/huong-dan-mua-hang-v2", data={"password": "x"})
    resp = await client.post("/blog/huong-dan-mua-hang-v2", data={"password": "khac1234"}, allow_redirects=False)
    assert resp.status == 429

    await login(client)
    listing = await (await client.get("/api/admin/posts")).json()
    assert listing[0]["views"] >= 2
    assert (await client.delete(f"/api/admin/posts/{pid}", headers=H)).status == 200
    anon.clear()
    assert (await client.get("/blog/huong-dan-mua-hang-v2")).status == 404


async def test_slug_conflict(client):
    await login(client)
    a = await (await client.post("/api/admin/posts", json={"title": "Trùng"}, headers=H)).json()
    b = await (await client.post("/api/admin/posts", json={"title": "Trùng"}, headers=H)).json()
    assert a["slug"] == "trung" and b["slug"] == "trung-2"
    resp = await client.patch(f"/api/admin/posts/{b['id']}", json={"slug": "trung"}, headers=H)
    assert resp.status == 400 and "đã được bài khác dùng" in (await resp.json())["error"]
    resp = await client.patch(f"/api/admin/posts/{b['id']}", json={"slug": "Đường Dẫn Mới"}, headers=H)
    assert (await resp.json())["slug"] == "duong-dan-moi"


@pytest.mark.parametrize("bad", [{"content": "x"}, {"content": {"type": "p"}}, {"cover_url": "javascript:x"}])
async def test_rejects_bad_input(client, bad):
    await login(client)
    p = await (await client.post("/api/admin/posts", json={}, headers=H)).json()
    assert p["slug"].startswith("bai-viet-")
    resp = await client.patch(f"/api/admin/posts/{p['id']}", json=bad, headers=H)
    assert resp.status == 400
