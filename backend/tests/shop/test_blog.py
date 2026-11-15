"""Blog: render whitelist (chống XSS), slug, public/private, mật khẩu, ảnh, xem trước."""

from app.modules.shop.services import blog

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
