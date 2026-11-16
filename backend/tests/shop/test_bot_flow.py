"""Chạy dispatcher thật với Bot giả (không gọi Telegram API) để kiểm tra các luồng handler chính."""

import itertools
from datetime import datetime

import pytest
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import AnswerCallbackQuery, GetMe, TelegramMethod
from aiogram.types import Update

from app.modules.shop.bot.setup import build_dispatcher
from app.modules.shop.config import Settings
from app.modules.shop.services.notification import Notifier

ADMIN, USER = 900, 555555


class FakeSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.sent: list[TelegramMethod] = []
        self._ids = itertools.count(1000)

    async def make_request(self, bot, method, timeout=None):  # noqa: ASYNC109 — chữ ký của BaseSession
        self.sent.append(method)
        if isinstance(method, GetMe):
            return method.__returning__(id=42, is_bot=True, first_name="Shop", username="shop_bot")
        if isinstance(method, AnswerCallbackQuery) or method.__returning__ is bool:
            return True
        if hasattr(method.__returning__, "model_validate"):
            return method.__returning__.model_validate(
                {
                    "message_id": next(self._ids),
                    "date": int(datetime.now().timestamp()),
                    "chat": {"id": getattr(method, "chat_id", 1) or 1, "type": "private"},
                    "text": "x",
                }
            )
        return True

    async def close(self) -> None:
        pass

    async def stream_content(self, *args, **kwargs):
        yield b""

    def texts(self) -> list[str]:
        return [str(getattr(m, "text", None) or getattr(m, "caption", None) or "") for m in self.sent]


_ids = itertools.count(1)


def _user(uid: int) -> dict:
    return {"id": uid, "is_bot": False, "first_name": f"U{uid}"}


def msg(uid: int, text: str) -> Update:
    message = {
        "message_id": next(_ids),
        "date": 0,
        "chat": {"id": uid, "type": "private"},
        "from": _user(uid),
        "text": text,
    }
    if text.startswith("/"):
        message["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    return Update.model_validate({"update_id": next(_ids), "message": message})


def cb(uid: int, data: str) -> Update:
    return Update.model_validate(
        {
            "update_id": next(_ids),
            "callback_query": {
                "id": str(next(_ids)),
                "chat_instance": "c",
                "from": _user(uid),
                "data": data,
                "message": {"message_id": 1, "date": 0, "chat": {"id": uid, "type": "private"}, "text": "old"},
            },
        }
    )


def _detach_module_routers() -> None:
    """Router của aiogram chỉ gắn được vào 1 cha; mỗi test dựng dispatcher mới nên tháo ra trước."""
    from app.modules.shop.bot.handlers.admin import broadcast, catalog, orders, panel, users
    from app.modules.shop.bot.handlers.user import (
        account,
        binance_pay,
        fallback,
        game,
        qr_pay,
        rewards,
        shop,
        start,
        topup,
        warranty,
        xenmeta_link,
    )
    from app.modules.shop.bot.handlers.user import orders as user_orders

    admin_mods = (broadcast, catalog, orders, panel, users)
    user_mods = (
        account,
        binance_pay,
        fallback,
        game,
        qr_pay,
        rewards,
        shop,
        start,
        topup,
        user_orders,
        warranty,
        xenmeta_link,
    )
    for mod in admin_mods + user_mods:
        mod.router._parent_router = None


@pytest.fixture
def harness(sessionmaker):
    _detach_module_routers()
    settings = Settings(
        _env_file=None,
        bot_token="42:TEST",
        stock_encryption_key="unused-in-tests",
        admin_ids=[ADMIN],
        redis_url=None,
        throttle_rate=0,
        bank_bin="970422",
        bank_account_no="0123",
    )
    fake = FakeSession()
    bot = Bot("42:TEST", session=fake, default=DefaultBotProperties(parse_mode="HTML"))
    notifier = Notifier(bot, settings.admin_ids)
    dp = build_dispatcher(settings, sessionmaker, MemoryStorage(), notifier)

    async def send(update: Update) -> list[str]:
        before = len(fake.sent)
        await dp.feed_update(bot, update)
        return fake.texts()[before:]

    send.fake = fake
    send.settings = settings
    send.notifier = notifier
    return send


async def test_full_shop_flow(harness):
    send = harness
    # Admin tạo danh mục, sản phẩm, nhập kho
    await send(msg(ADMIN, "/start"))
    await send(cb(ADMIN, "adm:cat:0:add"))
    await send(msg(ADMIN, "Facebook"))
    await send(cb(ADMIN, "adm:cat:1:addprod"))
    await send(msg(ADMIN, "Via VN"))
    await send(msg(ADMIN, "15k"))
    await send(msg(ADMIN, "-"))
    await send(cb(ADMIN, "adm:prod:1:stock"))
    out = await send(msg(ADMIN, "uid1|p1\nuid2|p2\n\nuid3|p3"))
    assert "Đã thêm <b>3</b> item" in out[0]

    # Đang ở bước nhập kho mà gõ lệnh -> phải thoát state, không bị lưu thành hàng
    out = await send(msg(ADMIN, f"/addbal {USER} 100000"))
    assert "Không tìm thấy user" in out[0]

    # User mua hàng
    await send(msg(USER, "/start"))
    out = await send(msg(ADMIN, f"/addbal {USER} 100k"))
    assert "+100.000đ" in out[0]

    out = await send(cb(USER, "prd:1"))
    assert "Còn: <b>3</b>" in out[0]
    out = await send(cb(USER, "qty:1:2"))
    assert "Thành tiền: <b>30.000đ</b>" in out[0]
    out = await send(cb(USER, "buy:confirm"))
    assert any("Mua hàng thành công" in t for t in out)
    assert any("uid1|p1" in t and "uid2|p2" in t for t in out)

    # Bấm xác nhận lần nữa không mua thêm
    out = await send(cb(USER, "buy:confirm"))
    assert "Mua hàng thành công" not in " ".join(out)

    out = await send(msg(USER, "👤 Tài khoản"))
    assert "Số dư: <b>70.000đ</b>" in out[0]

    # User thường không vào được admin
    out = await send(msg(USER, "/admin"))
    assert "Bảng quản trị" not in out[0]

    # Ban
    await send(msg(ADMIN, f"/ban {USER}"))
    out = await send(msg(USER, "🛍 Mua hàng"))
    assert "bị khóa" in out[0]


async def test_qr_payment_flow(harness, sessionmaker):
    from app.modules.shop.bot.order_flow import notify_payment_result
    from app.modules.shop.services.payment.base import PaymentEvent
    from app.modules.shop.services.payment.processing import process_payment

    send = harness
    await send(msg(ADMIN, "/start"))
    await send(cb(ADMIN, "adm:cat:0:add"))
    await send(msg(ADMIN, "Gmail"))
    await send(cb(ADMIN, "adm:cat:1:addprod"))
    await send(msg(ADMIN, "Gmail US"))
    await send(msg(ADMIN, "4000"))
    await send(msg(ADMIN, "-"))
    await send(cb(ADMIN, "adm:prod:1:stock"))
    await send(msg(ADMIN, "g1|p1\ng2|p2\ng3|p3"))

    await send(msg(USER, "/start"))
    out = await send(cb(USER, "qty:1:2"))
    assert "Thành tiền: <b>8.000đ</b>" in out[0]
    out = await send(cb(USER, "buy:qr"))
    qr = next(t for t in out if "Thanh toán đơn" in t)
    assert "Số tiền: <b>8.000đ</b>" in qr
    code = qr.split("Nội dung: <code>")[1].split("</code>")[0]
    photo = next(m for m in send.fake.sent if type(m).__name__ == "SendPhoto")
    # Ảnh QR do bot tự tạo (gửi file), không phụ thuộc img.vietqr.io
    assert photo.photo.filename == f"QR_{code}.png" and photo.photo.data.startswith(b"\x89PNG")

    # Hàng đang giữ: người khác chỉ thấy còn 1
    out = await send(cb(USER + 1, "prd:1"))
    assert "Còn: <b>1</b>" in out[0]

    # Tiền về qua webhook -> tự giao hàng
    before = len(send.fake.sent)
    async with sessionmaker() as session:
        result = await process_payment(session, PaymentEvent("sepay", "x1", 8000, f"CT {code}"), prefix="NAP")
    await notify_payment_result(send.notifier, send.settings, result)
    delivered = send.fake.texts()[before:]
    assert any("Đã nhận <b>8.000đ</b>" in t for t in delivered)
    assert any("Mua hàng thành công" in t for t in delivered)
    assert any("g1|p1" in t and "g2|p2" in t for t in delivered)

    out = await send(msg(USER, "📦 Đơn hàng"))
    assert "Đơn hàng của bạn" in out[0]


async def test_shop_home_shows_pinned_and_uncategorized(harness, sessionmaker):
    from app.modules.shop.db.models import Category, Product

    async with sessionmaker() as s:
        cat = Category(name="Facebook")
        s.add(cat)
        await s.flush()
        s.add_all(
            [
                Product(category_id=cat.id, name="Via thường", price=1000),
                Product(category_id=cat.id, name="Via HOT", price=5000, is_pinned=True),
                Product(category_id=None, name="Proxy lẻ", price=2000),
                Product(category_id=None, name="Ẩn", price=1, is_active=False),
            ]
        )
        await s.commit()

    send = harness
    await send(msg(USER, "/start"))
    out = await send(msg(USER, "🛍 Mua hàng"))
    assert "Cửa hàng" in out[0]
    markup = send.fake.sent[-1].reply_markup.inline_keyboard
    labels = [row[0].text for row in markup]
    # Mặc định: lưới danh mục trước, rồi sản phẩm ghim, rồi sản phẩm không danh mục (full width)
    assert labels[0] == "📂 Facebook"
    assert labels[1].startswith("📌Via HOT") and "📦 ∞" not in labels[1]
    assert labels[2].startswith("Proxy lẻ | 2.000đ | 📦")
    assert not any("Ẩn" in t for t in labels)

    # Sản phẩm không danh mục: nút quay lại về màn hình cửa hàng
    proxy_cb = markup[2][0].callback_data
    await send(cb(USER, proxy_cb))
    back = send.fake.sent[-2].reply_markup.inline_keyboard[-1][0]
    assert back.callback_data == "nav:shop"


async def test_digital_delivery_with_note_and_file(harness, sessionmaker, tmp_path):
    from app.modules.shop.db.models import Category, DeliveryType, Product, StockItem, User

    send = harness
    send.settings.data_dir = str(tmp_path)
    (tmp_path / "files").mkdir()
    stored = "a" * 32 + ".zip"
    (tmp_path / "files" / stored).write_bytes(b"PK tool")
    async with sessionmaker() as s:
        cat = Category(name="Tool")
        s.add(cat)
        await s.flush()
        tool = Product(
            category_id=cat.id,
            name="Tool reg FB",
            price=100_000,
            delivery_type=DeliveryType.DIGITAL,
            delivery_note="Link: https://example.com/tool\nPass giải nén: 123",
            file_path=stored,
            file_name="ToolRegFB.zip",
        )
        keyed = Product(category_id=cat.id, name="Tool có key", price=50_000, delivery_note="Tải tool: https://dl")
        s.add_all([tool, keyed])
        await s.flush()
        s.add(StockItem(product_id=keyed.id, content="KEY-ABC-123"))
        s.add(User(id=USER, full_name="U", balance=500_000))
        await s.commit()
        tool_id, keyed_id = tool.id, keyed.id

    await send(msg(USER, "/start"))
    out = await send(cb(USER, f"prd:{tool_id}"))
    assert "∞" in out[0]
    await send(cb(USER, f"qty:{tool_id}:1"))
    before = len(send.fake.sent)
    await send(cb(USER, "buy:confirm"))
    sent = send.fake.sent[before:]
    texts_out = send.fake.texts()[before:]
    assert any("Mua hàng thành công" in t for t in texts_out)
    assert any("Pass giải nén: 123" in t for t in texts_out)
    docs = [m for m in sent if type(m).__name__ == "SendDocument"]
    assert docs and docs[0].document.filename == "ToolRegFB.zip"

    # Sản phẩm kho có nội dung gửi kèm: nhận key + link tải
    await send(cb(USER, f"qty:{keyed_id}:1"))
    before = len(send.fake.sent)
    await send(cb(USER, "buy:confirm"))
    texts_out = send.fake.texts()[before:]
    assert any("KEY-ABC-123" in t for t in texts_out)
    assert any("Tải tool: https://dl" in t for t in texts_out)


async def test_payment_buttons_and_warranty_claim(harness, sessionmaker):
    from app.modules.shop.db.models import Category, Product, StockItem, User, WarrantyUnit

    async with sessionmaker() as s:
        cat = Category(name="FB")
        s.add(cat)
        await s.flush()
        p = Product(category_id=cat.id, name="Via BH", price=30_000, warranty_unit=WarrantyUnit.DAY, warranty_value=3)
        s.add(p)
        await s.flush()
        s.add_all([StockItem(product_id=p.id, content=f"via{i}|pw") for i in range(3)])
        s.add(User(id=USER, full_name="U", balance=10_000))
        await s.commit()
        pid = p.id

    send = harness
    await send(msg(USER, "/start"))
    out = await send(cb(USER, f"prd:{pid}"))
    assert "Bảo hành: <b>3 ngày</b>" in out[0]
    # Trang sản phẩm chỉ có "Mua ngay", không bắt chọn số lượng trước
    detail_kb = send.fake.sent[-2].reply_markup.inline_keyboard
    assert detail_kb[0][0].text == "🛒 Mua ngay"
    await send(cb(USER, detail_kb[0][0].callback_data))
    rows = send.fake.sent[-2].reply_markup.inline_keyboard
    assert [b.text for b in rows[0]] == ["·", "Số lượng: 1 ✏️", "➕"]  # còn 3 item -> chỉnh được 1..3
    assert rows[1][0].text == "💳 Thanh toán QR" and rows[2][0].text.startswith("💰 Thanh toán bằng số dư")
    out = await send(cb(USER, "qs:1"))
    assert "Số lượng: <b>2</b>" in out[0]
    await send(cb(USER, "qs:1"))
    out = await send(cb(USER, "qs:1"))  # vượt tồn kho -> báo, không đổi
    assert any("từ 1 đến 3" in t for t in out)
    await send(cb(USER, "qs:-1"))
    await send(cb(USER, "qs:-1"))

    # Ví thiếu tiền: báo thiếu, giữ nguyên màn hình (không tạo đơn)
    out = await send(cb(USER, "buy:confirm"))
    assert any("chưa đủ" in t for t in out)
    async with sessionmaker() as s:
        u = await s.get(User, USER)
        u.balance = 100_000
        await s.commit()
    await send(cb(USER, "buy:confirm"))

    out = await send(cb(USER, "ord:1:view"))
    assert "Bảo hành: 3 ngày — còn đến" in out[0]
    kb_rows = send.fake.sent[-2].reply_markup.inline_keyboard
    assert kb_rows[0][0].text == "🛡 Yêu cầu bảo hành"

    await send(cb(USER, kb_rows[0][0].callback_data))
    before = len(send.fake.sent)
    out = await send(msg(USER, "via0 bị checkpoint"))
    assert any("Đã gửi yêu cầu bảo hành" in t for t in out)
    assert any("Yêu cầu bảo hành #1" in t and "via0 bị checkpoint" in t for t in send.fake.texts()[before:])

    out = await send(cb(USER, "ord:1:view"))
    assert "Đang chờ xử lý" in out[0]
    assert all(r[0].text != "🛡 Yêu cầu bảo hành" for r in send.fake.sent[-2].reply_markup.inline_keyboard)


async def test_checkin_and_refer_buttons(harness, sessionmaker):
    from app.modules.shop.services import checkin, referral

    async with sessionmaker() as s:
        await checkin.update_config(s, enabled=True, base=700, step=100, max_streak=5, require_deposit=False)
        await referral.update_config(s, enabled=True, percent=7)

    send = harness
    await send(msg(USER, "/start"))
    menu = [b.text for row in send.fake.sent[-1].reply_markup.keyboard for b in row]
    assert "📅 Điểm danh" in menu and "🤝 Giới thiệu" in menu

    out = await send(msg(USER, "📅 Điểm danh"))
    assert "+<b>700đ</b>" in out[0] and "800đ" in out[0]
    out = await send(msg(USER, "📅 Điểm danh"))
    assert "đã điểm danh rồi" in out[0]

    out = await send(msg(USER, "🤝 Giới thiệu"))
    assert "<b>7%</b>" in out[-1] and f"start=ref_{USER}" in out[-1]
    share = send.fake.sent[-1].reply_markup.inline_keyboard[0][0]
    assert share.url.startswith("https://t.me/share/url?url=")


async def test_referral_link_gives_welcome_coupon_auto_applied(harness, sessionmaker):
    from app.modules.shop.db.models import Category, Product, StockItem, User
    from app.modules.shop.services import referral

    referrer_id = USER + 50
    async with sessionmaker() as s:
        s.add(User(id=referrer_id, full_name="Ref"))
        cat = Category(name="X")
        s.add(cat)
        await s.flush()
        p = Product(category_id=cat.id, name="Via", price=100_000)
        s.add(p)
        await s.flush()
        s.add(StockItem(product_id=p.id, content="v1|p"))
        await s.commit()
        await referral.update_config(s, enabled=True, percent=5, welcome_percent=10)
        pid = p.id

    send = harness
    out = await send(msg(USER, f"/start ref_{referrer_id}"))
    assert any("Quà chào mừng" in t and "giảm <b>10%</b>" in t for t in out)
    async with sessionmaker() as s:
        u = await s.get(User, USER)
        assert u.referrer_id == referrer_id
        u.balance = 200_000
        await s.commit()

    detail = await send(cb(USER, f"prd:{pid}"))
    assert detail
    out = await send(cb(USER, f"qty:{pid}:1"))
    assert "Đã tự áp mã chào mừng" in out[0] and "Thành tiền: <b>90.000đ</b>" in out[0]
    before = len(send.fake.sent)
    await send(cb(USER, "buy:confirm"))
    sent = [(getattr(m, "chat_id", None), getattr(m, "text", "") or "") for m in send.fake.sent[before:]]
    assert any(chat == referrer_id and "4.500đ" in text for chat, text in sent)


async def test_shop_grid_icons_styles_and_fallback(harness, sessionmaker):
    from aiogram.exceptions import TelegramBadRequest
    from aiogram.methods import EditMessageText, SendMessage

    from app.modules.shop.bot.handlers.user import shop as shop_handlers
    from app.modules.shop.db.models import Category, Product
    from app.modules.shop.services import shop_layout

    async with sessionmaker() as s:
        cats = [
            Category(name=n, sort_order=i) for i, n in enumerate(["Adobe", "Canva", "ChatGPT", "Claude", "Netflix"])
        ]
        cats[0].icon = "5368324170671202286"  # ID custom emoji (logo)
        cats[1].icon = "🎨"
        cats[2].button_style = "success"
        s.add_all(cats)
        await s.flush()
        s.add(
            Product(
                category_id=None,
                name="Slot Google AI Pro",
                price=25_000,
                is_pinned=True,
                icon="🔥",
                button_style="danger",
            )
        )
        await s.commit()
        await shop_layout.update_layout(s, category_columns=3, order="categories_first", show_stock=True)

    send = harness
    shop_handlers._icons_rejected = False
    await send(msg(USER, "/start"))
    await send(msg(USER, "🛍 Mua hàng"))
    rows = send.fake.sent[-1].reply_markup.inline_keyboard
    assert [len(r) for r in rows] == [3, 2, 1]  # 5 danh mục xếp lưới 3 cột + 1 sản phẩm full width
    adobe, canva, gpt = rows[0]
    assert adobe.text == "Adobe" and adobe.icon_custom_emoji_id == "5368324170671202286"
    assert canva.text == "🎨 Canva" and canva.icon_custom_emoji_id is None
    assert gpt.style == "success" and gpt.text == "📂 ChatGPT"
    assert rows[2][0].text.startswith("🔥 Slot Google AI Pro | 25.000đ") and rows[2][0].style == "danger"

    # Telegram từ chối icon (chủ bot không có Premium) -> tự gửi lại không icon
    original = send.fake.make_request

    async def reject_icons(bot, method, timeout=None):  # noqa: ASYNC109
        markup = getattr(method, "reply_markup", None)
        if (
            isinstance(method, (SendMessage, EditMessageText))
            and markup is not None
            and any(getattr(b, "icon_custom_emoji_id", None) for r in markup.inline_keyboard for b in r)
        ):
            raise TelegramBadRequest(method=method, message="Bad Request: custom emoji not allowed")
        return await original(bot, method, timeout)

    send.fake.make_request = reject_icons
    await send(msg(USER, "🛍 Mua hàng"))
    rows = send.fake.sent[-1].reply_markup.inline_keyboard
    assert rows[0][0].text == "Adobe" and rows[0][0].icon_custom_emoji_id is None
    assert shop_handlers._icons_rejected is True
    shop_handlers._icons_rejected = False


async def test_admin_emoji_command_returns_ids(harness):
    send = harness
    await send(msg(ADMIN, "/start"))
    out = await send(msg(ADMIN, "/emoji"))
    assert "custom emoji" in out[0]
    upd = Update.model_validate(
        {
            "update_id": 99001,
            "message": {
                "message_id": 99001,
                "date": 0,
                "chat": {"id": ADMIN, "type": "private"},
                "from": {"id": ADMIN, "is_bot": False, "first_name": "A"},
                "text": "AB",
                "entities": [
                    {"type": "custom_emoji", "offset": 0, "length": 1, "custom_emoji_id": "5368324170671202286"},
                    {"type": "custom_emoji", "offset": 1, "length": 1, "custom_emoji_id": "5377498341074542641"},
                ],
            },
        }
    )
    out = await send(upd)
    assert "<code>5368324170671202286</code>" in out[0] and "<code>5377498341074542641</code>" in out[0]
    # User thường không dùng được
    out = await send(msg(USER, "/emoji"))
    assert "custom emoji" not in " ".join(out)


async def test_binance_pay_topup_and_order(harness, sessionmaker, monkeypatch):
    from datetime import UTC, datetime
    from decimal import Decimal

    from pydantic import SecretStr

    from app.modules.shop.bot import crypto_flow, texts
    from app.modules.shop.bot.handlers.user import binance_pay
    from app.modules.shop.services import crypto_pay
    from app.modules.shop.services.payment.binance import PayTxn

    send = harness
    send.settings.binance_api_key = SecretStr("k")
    send.settings.binance_api_secret = SecretStr("s")
    incoming: list[PayTxn] = []

    class Client:
        async def pay_transactions(self, start_ms=None, limit=100):
            return list(incoming)

    monkeypatch.setattr(crypto_flow, "make_client", lambda settings: Client())
    crypto_flow._last_ok_ms = 0

    def pay(amount: str, tid: str) -> None:
        now = int(datetime.now(UTC).timestamp() * 1000)
        incoming.append(PayTxn(tid, now, Decimal(amount), "USDT", "C2C", "", "Payer", "1", {"transactionId": tid}))

    await send(msg(ADMIN, "/start"))
    await send(cb(ADMIN, "adm:cat:0:add"))
    await send(msg(ADMIN, "Proxy"))
    await send(cb(ADMIN, "adm:cat:1:addprod"))
    await send(msg(ADMIN, "Proxy VN"))
    await send(msg(ADMIN, "50000"))
    await send(msg(ADMIN, "-"))
    await send(cb(ADMIN, "adm:prod:1:stock"))
    await send(msg(ADMIN, "px1\npx2"))

    await send(msg(USER, "/start"))
    # Chưa bật trên web admin: không có nút USDT
    await send(msg(USER, texts.BTN_TOPUP))
    assert "bnb:menu" not in str(send.fake.sent[-1].reply_markup)
    async with sessionmaker() as session:
        await crypto_pay.update_config(session, enabled=True, pay_id="123456789", rate=25_000)

    await send(msg(USER, texts.BTN_TOPUP))
    assert "bnb:menu" in str(send.fake.sent[-1].reply_markup)
    out = await send(cb(USER, "bnb:menu:0"))
    assert "1 USDT = 25.000đ" in out[0]
    out = await send(cb(USER, "bnb:amt:0"))
    out = await send(msg(USER, "4"))
    invoice = out[0]
    assert "<code>4.00</code>" in invoice and "<code>123456789</code>" in invoice and "100.000đ" in invoice
    async with sessionmaker() as session:
        inv = (await crypto_pay.recent_invoices(session, 1))[0]
    out = await send(cb(USER, f"bnb:check:{inv.id}"))  # chưa có tiền
    pay("4.00", "TX-topup")
    binance_pay._last_check.clear()  # bỏ qua thời gian chờ 10 giây giữa 2 lần bấm
    out = await send(cb(USER, f"bnb:check:{inv.id}"))
    assert any("Nạp thành công <b>100.000đ</b>" in t for t in out)

    # Mua đơn 2 × 50.000đ = 100.000đ = 4 USDT bằng Binance Pay
    await send(cb(USER, "qty:1:2"))
    out = await send(cb(USER, "buy:bnb"))
    order_invoice = next(t for t in out if "Thanh toán qua Binance Pay" in t)
    assert "<code>4.00</code>" in order_invoice and "Đơn <code>DH" in order_invoice
    async with sessionmaker() as session:
        inv2 = (await crypto_pay.recent_invoices(session, 1))[0]
    assert inv2.purpose == "order"
    # Bấm "Xem lại QR" ở đơn đang chờ -> hiện lại hóa đơn USDT (không phải QR ngân hàng)
    out = await send(cb(USER, f"opay:{inv2.order_id}:qr"))
    assert any("Thanh toán qua Binance Pay" in t for t in out)
    pay("4.00", "TX-order")
    binance_pay._last_check.clear()
    out = await send(cb(USER, f"bnb:check:{inv2.id}"))
    assert any("Mua hàng thành công" in t for t in out)
    assert any("px1" in t and "px2" in t for t in out)
