"""Blog: render tài liệu Tiptap -> HTML an toàn, slug, mật khẩu bài viết, ảnh upload.

Nội dung bài lưu dạng JSON của Tiptap. HTML public KHÔNG lấy từ trình duyệt mà được dựng lại ở server
qua whitelist node/mark/thuộc tính dưới đây, nên không thể chèn script/thuộc tính lạ vào trang public.
"""

from __future__ import annotations

import hashlib
import hmac
import html
import re
import secrets
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from app.modules.shop.config import Settings
from app.modules.shop.services.errors import ServiceError

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_DEPTH = 40
_MEDIA_RE = re.compile(r"^[0-9a-f]{32}\.(png|jpg|gif|webp)$")
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_LANG_RE = re.compile(r"^[a-zA-Z0-9+#._-]{1,24}$")
_HIGHLIGHT_RE = re.compile(r"^#[0-9a-fA-F]{3,8}$")


class BlogError(ServiceError):
    pass


# ---------------- slug ----------------


def slugify(text: str, max_len: int = 80) -> str:
    """'Hướng dẫn Đăng ký TK' -> 'huong-dan-dang-ky-tk'."""
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:max_len].rstrip("-")


def valid_slug(slug: str) -> bool:
    return bool(_SLUG_RE.match(slug)) and len(slug) <= 120


# ---------------- mật khẩu ----------------


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        _, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1, dklen=32)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


def unlock_token(secret: str, post_id: int, password_hash: str) -> str:
    """Cookie mở khóa bài: gắn với hash mật khẩu hiện tại -> đổi/bỏ mật khẩu là cookie cũ hết hiệu lực."""
    msg = f"post-unlock:{post_id}:{password_hash}".encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def unlock_cookie_name(post_id: int) -> str:
    return f"post_{post_id}"


# ---------------- ảnh ----------------


def media_dir(settings: Settings) -> Path:
    path = Path(settings.data_dir) / "media"
    path.mkdir(parents=True, exist_ok=True)
    return path


def media_path(settings: Settings, name: str) -> Path | None:
    if not _MEDIA_RE.match(name):
        return None
    return media_dir(settings) / name


def sniff_image(data: bytes) -> str | None:
    """Đoán định dạng ảnh từ magic bytes (không tin đuôi file / Content-Type gửi lên). Không nhận SVG."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def save_image(settings: Settings, data: bytes) -> str:
    """Lưu ảnh, trả về URL public /media/<tên>. Cùng nội dung -> cùng tên (không lưu trùng)."""
    if not data:
        raise BlogError("File rỗng")
    if len(data) > MAX_IMAGE_BYTES:
        raise BlogError("Ảnh tối đa 10MB")
    ext = sniff_image(data)
    if ext is None:
        raise BlogError("Chỉ nhận ảnh PNG, JPG, GIF hoặc WEBP")
    name = f"{hashlib.sha256(data).hexdigest()[:32]}.{ext}"
    target = media_dir(settings) / name
    if not target.exists():
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(target)
    return f"/media/{name}"


# ---------------- render Tiptap JSON -> HTML ----------------


def safe_url(url: object, *, image: bool = False) -> str | None:
    """Chỉ cho phép http(s), mailto, tel, đường dẫn tương đối và #anchor. Ảnh: http(s) hoặc /media/."""
    if not isinstance(url, str):
        return None
    url = url.strip()
    if not url or len(url) > 2000 or any(ord(c) < 32 for c in url):
        return None
    if image:
        if url.startswith("/media/") and _MEDIA_RE.match(url[len("/media/") :]):
            return url
        return url if urlsplit(url).scheme in ("http", "https") and urlsplit(url).netloc else None
    if url.startswith("#"):
        return url
    if url.startswith("/") and not url.startswith("//"):
        return url
    scheme = urlsplit(url).scheme.lower()
    if scheme in ("http", "https"):
        return url if urlsplit(url).netloc else None
    if scheme in ("mailto", "tel"):
        return url
    if not scheme and "." in url.split("/")[0]:
        return "https://" + url  # "google.com" -> https://google.com
    return None


@dataclass
class Rendered:
    html: str
    text: str
    headings: list[tuple[int, str, str]] = field(default_factory=list)  # (level, id, text)
    first_image: str | None = None
    paragraphs: list[str] = field(default_factory=list)

    @property
    def summary_text(self) -> str:
        """Văn bản cho mô tả tự động: chỉ lấy các đoạn văn (bỏ tiêu đề, danh sách, code)."""
        return " ".join(self.paragraphs) or self.text

    @property
    def word_count(self) -> int:
        return len(self.text.split())


class _Renderer:
    def __init__(self) -> None:
        self.text_parts: list[str] = []
        self.headings: list[tuple[int, str, str]] = []
        self.first_image: str | None = None
        self.paragraphs: list[str] = []
        self._ids: set[str] = set()
        self._list_depth = 0

    # -- inline --
    def text(self, node: dict) -> str:
        raw = node.get("text")
        if not isinstance(raw, str):
            return ""
        self.text_parts.append(raw)
        out = html.escape(raw, quote=False)
        marks = node.get("marks") if isinstance(node.get("marks"), list) else []
        link = None
        for mark in marks:
            if not isinstance(mark, dict):
                continue
            kind = mark.get("type")
            attrs = mark.get("attrs") if isinstance(mark.get("attrs"), dict) else {}
            if kind == "bold":
                out = f"<strong>{out}</strong>"
            elif kind == "italic":
                out = f"<em>{out}</em>"
            elif kind == "underline":
                out = f"<u>{out}</u>"
            elif kind == "strike":
                out = f"<s>{out}</s>"
            elif kind == "code":
                out = f"<code>{out}</code>"
            elif kind == "highlight":
                color = attrs.get("color")
                if isinstance(color, str) and _HIGHLIGHT_RE.match(color):
                    out = f'<mark style="background-color:{color}">{out}</mark>'
                else:
                    out = f"<mark>{out}</mark>"
            elif kind == "link":
                link = safe_url(attrs.get("href"))
        if link:
            external = link.startswith(("http://", "https://"))
            rel = ' target="_blank" rel="noopener noreferrer nofollow ugc"' if external else ""
            out = f'<a href="{html.escape(link)}"{rel}>{out}</a>'
        return out

    def children(self, node: dict, depth: int) -> str:
        content = node.get("content")
        if not isinstance(content, list) or depth > MAX_DEPTH:
            return ""
        return "".join(self.node(child, depth + 1) for child in content if isinstance(child, dict))

    def _block_break(self) -> None:
        self.text_parts.append("\n")

    def _heading_id(self, text: str) -> str:
        base = slugify(text, 60) or "muc"
        hid, n = base, 2
        while hid in self._ids:
            hid, n = f"{base}-{n}", n + 1
        self._ids.add(hid)
        return hid

    def _in_list(self, node: dict, depth: int) -> str:
        self._list_depth += 1
        try:
            return self.children(node, depth)
        finally:
            self._list_depth -= 1

    # -- block --
    def node(self, node: dict, depth: int = 0) -> str:  # noqa: C901, PLR0911, PLR0912 — switch theo loại node
        kind = node.get("type")
        attrs = node.get("attrs") if isinstance(node.get("attrs"), dict) else {}
        if kind == "text":
            return self.text(node)
        if kind == "hardBreak":
            self.text_parts.append("\n")
            return "<br>"
        if kind == "doc":
            return self.children(node, depth)
        if kind == "paragraph":
            start = len(self.text_parts)
            inner = self.children(node, depth)
            plain = "".join(self.text_parts[start:]).strip()
            if plain and not self._list_depth:
                self.paragraphs.append(plain)
            self._block_break()
            return f"<p>{inner}</p>" if inner else _EMPTY_P
        if kind == "heading":
            level = attrs.get("level") if attrs.get("level") in (1, 2, 3) else 2
            start = len(self.text_parts)
            inner = self.children(node, depth)
            plain = "".join(self.text_parts[start:]).strip()
            self._block_break()
            if not plain:
                return ""
            hid = self._heading_id(plain)
            self.headings.append((level, hid, plain))
            # H1 trong bài hiển thị cỡ h2 (tiêu đề bài đã là h1 của trang)
            tag = {1: "h2", 2: "h3", 3: "h4"}[level]
            anchor = f'<a class="anchor" href="#{hid}" aria-hidden="true">#</a>'
            return f'<{tag} id="{hid}" class="h{level}">{anchor}{inner}</{tag}>'
        if kind == "blockquote":
            return f"<blockquote>{self.children(node, depth)}</blockquote>"
        if kind == "bulletList":
            return f"<ul>{self.children(node, depth)}</ul>"
        if kind == "orderedList":
            start = attrs.get("start")
            start_attr = f' start="{start}"' if isinstance(start, int) and start != 1 and 0 <= start < 100000 else ""
            return f"<ol{start_attr}>{self.children(node, depth)}</ol>"
        if kind == "listItem":
            return f"<li>{self._in_list(node, depth)}</li>"
        if kind == "taskList":
            return f'<ul class="tasks">{self.children(node, depth)}</ul>'
        if kind == "taskItem":
            done = attrs.get("checked") is True
            box = f'<span class="check" aria-hidden="true">{"✓" if done else ""}</span>'
            label = "Đã xong: " if done else "Chưa xong: "
            return (
                f'<li class="task{" done" if done else ""}">{box}<span class="sr">{label}</span>'
                f"<div>{self._in_list(node, depth)}</div></li>"
            )
        if kind == "codeBlock":
            lang = attrs.get("language")
            lang = lang if isinstance(lang, str) and _LANG_RE.match(lang) else ""
            code = "".join(
                c.get("text", "")
                for c in node.get("content") or []
                if isinstance(c, dict) and isinstance(c.get("text"), str)
            )
            self.text_parts.append(code + "\n")
            label = f'<span class="lang">{html.escape(lang)}</span>' if lang else ""
            cls = f' class="language-{html.escape(lang)}"' if lang else ""
            return f"<pre>{label}<code{cls}>{html.escape(code, quote=False)}</code></pre>"
        if kind == "horizontalRule":
            return "<hr>"
        if kind == "image":
            src = safe_url(attrs.get("src"), image=True)
            if not src:
                return ""
            alt = attrs.get("alt") if isinstance(attrs.get("alt"), str) else ""
            title = attrs.get("title") if isinstance(attrs.get("title"), str) else ""
            self.first_image = self.first_image or src
            caption = f"<figcaption>{html.escape(title)}</figcaption>" if title else ""
            return (
                f'<figure><img src="{html.escape(src)}" alt="{html.escape(alt)}" loading="lazy" decoding="async">'
                f"{caption}</figure>"
            )
        # node lạ: bỏ thẻ, giữ nội dung con (nếu có)
        return self.children(node, depth)


_EMPTY_P = "<p><br></p>"


def render(doc: object) -> Rendered:
    r = _Renderer()
    out = r.node(doc) if isinstance(doc, dict) else ""
    while out.endswith(_EMPTY_P):  # bỏ đoạn trống cuối bài (Tiptap luôn giữ 1 dòng trống ở cuối)
        out = out[: -len(_EMPTY_P)]
    text = re.sub(r"[ \t]+", " ", "".join(r.text_parts))
    text = re.sub(r"\n{2,}", "\n", text).strip()
    return Rendered(out, text, r.headings, r.first_image, r.paragraphs)


def excerpt(text: str, limit: int = 180) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(",.;:-") + "…"


def reading_minutes(words: int) -> int:
    return max(1, round(words / 220))


def empty_doc() -> dict:
    return {"type": "doc", "content": [{"type": "paragraph"}]}
