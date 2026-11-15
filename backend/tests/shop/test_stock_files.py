"""Hàng dạng file: nhập zip (tự tách item), mã hóa trong kho, giao nguyên file."""

import io
import zipfile

import pytest

from app.modules.shop.bot.delivery import send_items
from app.modules.shop.services import stock_files
from app.modules.shop.services.stock_files import StockFileError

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


def test_each_file_is_an_item_and_junk_skipped():
    data = make_zip(
        {
            "acc10.txt": COOKIE.encode(),
            "acc2.txt": b"cookie2",
            "acc1.txt": b"cookie1",
            "__MACOSX/._acc1.txt": b"junk",
            ".DS_Store": b"junk",
            "empty.txt": b"",
        }
    )
    items = stock_files.items_from_zip(data)
    assert names(items) == ["acc1.txt", "acc2.txt", "acc10.txt"]  # sắp xếp tự nhiên
    assert items[2].data == COOKIE.encode()


def test_single_root_folder_is_stripped():
    data = make_zip({"cookies/a.txt": b"A", "cookies/b.txt": b"B"})
    assert names(stock_files.items_from_zip(data)) == ["a.txt", "b.txt"]


def test_each_subfolder_is_one_item():
    data = make_zip(
        {
            "export/acc1/cookies.txt": b"c1",
            "export/acc1/info.txt": b"i1",
            "export/acc2/cookies.txt": b"c2",  # thư mục 1 file -> giao thẳng file
            "export/acc3/x.txt": b"c3",
            "export/acc3/y.txt": b"c3y",
        }
    )
    items = stock_files.items_from_zip(data)
    assert names(items) == ["acc1.zip", "cookies.txt", "acc3.zip"]
    with zipfile.ZipFile(io.BytesIO(items[0].data)) as zf:
        assert sorted(zf.namelist()) == ["acc1/cookies.txt", "acc1/info.txt"]
        assert zf.read("acc1/info.txt") == b"i1"


def test_windows_zip_names_and_errors():
    items = stock_files.items_from_zip(make_zip({"tài khoản 1.txt": b"x"}, utf8_flag=False))
    assert names(items) == ["tài khoản 1.txt"]
    with pytest.raises(StockFileError):
        stock_files.items_from_zip(b"not a zip")
    with pytest.raises(StockFileError):
        stock_files.items_from_zip(make_zip({"__MACOSX/a": b"x"}))
    with pytest.raises(StockFileError):
        stock_files.items_from_zip(make_zip({"big.txt": b"x" * (stock_files.MAX_ITEM_BYTES + 1)}))


def test_encode_decode_roundtrip_text_and_binary():
    text = stock_files.encode("c.txt", COOKIE.encode())
    assert text.startswith("@@file:t:c.txt\n") and stock_files.decode(text).data == COOKIE.encode()
    blob = bytes(range(256))
    enc = stock_files.encode("../x.bin", blob)
    item = stock_files.decode(enc)
    assert enc.startswith("@@file:b:") and item.data == blob and item.name == "x.bin"
    assert stock_files.decode("uid|pass") is None and stock_files.decode("@@file:t:x") is None
    assert stock_files.label(text).startswith("📎 c.txt (")
    assert stock_files.label("uid|pass") == "uid|pass"


class FakeBot:
    def __init__(self):
        self.messages: list[str] = []
        self.documents: list[tuple[str, bytes, str]] = []

    async def send_message(self, chat_id, text, **kw):
        self.messages.append(text)

    async def send_document(self, chat_id, document, caption=None, **kw):
        self.documents.append((document.filename, document.data, caption))


async def test_send_items_mixed_lines_and_files():
    bot = FakeBot()
    one = [stock_files.encode("acc1.txt", COOKIE.encode())]
    await send_items(bot, 1, "DHAAAA1111", one, inline_limit=10)
    assert bot.documents == [("acc1.txt", COOKIE.encode(), "📦 Hàng của đơn <code>DHAAAA1111</code>")]

    bot = FakeBot()
    many = ["uid|pass", stock_files.encode("a.txt", b"A"), stock_files.encode("a.txt", b"A2")]
    await send_items(bot, 1, "DHBBBB2222", many, inline_limit=10)
    assert len(bot.messages) == 1 and "uid|pass" in bot.messages[0] and "@@file" not in bot.messages[0]
    fname, data, caption = bot.documents[0]
    assert fname == "DHBBBB2222.zip" and "2 file" in caption
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert sorted(zf.namelist()) == ["a.txt", "a_2.txt"]
