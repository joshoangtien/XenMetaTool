"""Bản FastAPI (/api/shop) của các test web trong tests/shop/test_stock_files.py."""

import io
import zipfile

from aiohttp import FormData
from sqlalchemy import text

from app.modules.shop.services import order as order_service
from app.modules.shop.services import stock_files
from tests.shop.api.helpers import H, login
from tests.shop.conftest import make_product, make_user

COOKIE = (
    "# Netscape HTTP Cookie File\n"
    ".facebook.com\tTRUE\t/\tTRUE\t0\tc_user\t1000\n"
    ".facebook.com\tTRUE\t/\tTRUE\t0\txs\tabc\n"
)


def make_zip(files: dict[str, bytes], *, utf8_flag: bool = True) -> bytes:
    buf = io.BytesIO()
    swaps: list[tuple[bytes, bytes]] = []
    with zipfile.ZipFile(buf, "w") as zf:
        for i, (name, data) in enumerate(files.items()):
            if not utf8_flag:
                # mô phỏng zip tạo trên Windows: tên UTF-8 nhưng không bật cờ 0x800
                raw_name = name.encode("utf-8")
                placeholder = f"{i:0{len(raw_name)}d}".encode()
                swaps.append((placeholder, raw_name))
                name = placeholder.decode()
            zf.writestr(name, data)
    out = buf.getvalue()
    for placeholder, raw_name in swaps:
        out = out.replace(placeholder, raw_name)
    return out


def names(items):
    return [i.name for i in items]


class FakeBot:
    def __init__(self):
        self.messages: list[str] = []
        self.documents: list[tuple[str, bytes, str]] = []

    async def send_message(self, chat_id, text, **kw):
        self.messages.append(text)

    async def send_document(self, chat_id, document, caption=None, **kw):
        self.documents.append((document.filename, document.data, caption))


async def test_web_zip_import_purchase_and_download(client, session):
    await login(client)
    product = await make_product(session, price=20_000)
    pid = product.id
    form = FormData()
    form.add_field("dedupe", "1")
    form.add_field("file", make_zip({"a.txt": b"A", "b.txt": b"B", "dup.txt": b"A"}), filename="cookies.zip")
    form.add_field("file", COOKIE.encode(), filename="single.txt")
    resp = await client.post(f"/api/shop/products/{pid}/stock/files", data=form, headers=H)
    data = await resp.json()
    assert resp.status == 200, data
    assert data["added"] == 3 and data["skipped"] == 1 and data["stock"] == 3
    assert data["names"] == ["a.txt", "b.txt", "single.txt"]

    bad = FormData()
    bad.add_field("file", b"PK\x03\x04broken", filename="bad.zip")
    resp = await client.post(f"/api/shop/products/{pid}/stock/files", data=bad, headers=H)
    assert resp.status == 400 and "bad.zip" in (await resp.json())["detail"]

    preview = await (await client.get(f"/api/shop/products/{pid}/stock")).json()
    assert all(i["is_file"] and i["content"].startswith("📎 ") for i in preview)
    item_id = next(i["id"] for i in preview if "single.txt" in i["content"])
    resp = await client.get(f"/api/shop/stock/{item_id}/download")
    assert resp.status == 200 and await resp.read() == COOKIE.encode()
    assert "single.txt" in resp.headers["Content-Disposition"]

    await make_user(session, user_id=5001, balance=100_000)
    res = await order_service.purchase(session, 5001, pid, 2)
    files = [stock_files.decode(i.content) for i in res.items]
    assert [f.name for f in files] == ["a.txt", "b.txt"]
    order = await (await client.get(f"/api/shop/orders/{res.order.id}")).json()
    assert order["items"][0].startswith("📎 a.txt")

    # nội dung trong DB vẫn được mã hóa
    raw = (await session.execute(text("SELECT content FROM shop_stock_items"))).scalars().all()
    assert len(raw) == 3 and all("@@file" not in c and "c_user" not in c for c in raw)
