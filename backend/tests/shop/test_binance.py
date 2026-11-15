"""Binance Pay USDT (tài khoản cá nhân): ký request, hóa đơn số tiền riêng, khớp giao dịch, chốt đơn, vòng đọc."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.modules.shop.bot import crypto_flow
from app.modules.shop.config import Settings
from app.modules.shop.db.models import CryptoInvoice, OrderStatus, Payment, PaymentStatus, User
from app.modules.shop.db.repositories import OrderRepo
from app.modules.shop.services import crypto_pay
from app.modules.shop.services import order as order_service
from app.modules.shop.services.payment.binance import BinanceError, PayTxn, parse_txn, sign
from app.modules.shop.services.payment.processing import ProcessStatus
from tests.shop.conftest import make_product, make_user
from tests.shop.test_web import FakeNotifier
from tests.shop.test_web_admin import H, login

RATE = 25_000


def txn(amount, *, tid="T1", currency="USDT", note="", order_type="C2C", when=None):
    when = when or datetime.now(UTC)
    return PayTxn(
        txn_id=tid,
        time_ms=int(when.timestamp() * 1000),
        amount=Decimal(str(amount)),
        currency=currency,
        order_type=order_type,
        note=note,
        payer_name="Payer",
        payer_id="999",
        raw={"transactionId": tid},
    )


async def enable(session, pay_id="123456789", rate=RATE):
    return await crypto_pay.update_config(session, enabled=True, pay_id=pay_id, rate=rate)


def test_sign_matches_binance_doc_example():
    secret = "NhqPtmdSJYdKjVHjA7PZj4Mge3R5YNiP1e3UZjInClVN65XAbvqqM6A7H5fATj0j"
    query = (
        "symbol=LTCBTC&side=BUY&type=LIMIT&timeInForce=GTC&quantity=1&price=0.1&recvWindow=5000&timestamp=1499827319559"
    )
    assert sign(query, secret) == "c8db56825ae71d6d79447849e617115f4a920fa2acdcab2b053c4b2838bd6b71"


def test_amount_helpers():
    assert crypto_pay.parse_usdt("12.5") == 1250
    assert crypto_pay.parse_usdt("12,05 usdt") == 1205
    assert crypto_pay.parse_usdt("7") == 700
    assert crypto_pay.parse_usdt("1.234") is None and crypto_pay.parse_usdt("abc") is None
    assert crypto_pay.fmt_usdt(1205) == "12.05" and crypto_pay.fmt_usdt(7) == "0.07"
    assert crypto_pay.vnd_to_cents(100_000, RATE) == 400  # 4.00 USDT
    assert crypto_pay.vnd_to_cents(100_001, RATE) == 401  # làm tròn lên
    assert crypto_pay.cents_to_vnd(401, RATE) == 100_250


def test_parse_txn_variants():
    t = parse_txn(
        {
            "orderType": "C2C",
            "transactionId": "M_1",
            "transactionTime": 1700000000000,
            "amount": "10.03",
            "currency": "usdt",
            "payerInfo": {"name": "Ann", "binanceId": "42"},
            "remark": "bp7k2qx",
        }
    )
    assert t.currency == "USDT" and t.cents == 1003 and t.exact_cents and t.note == "bp7k2qx" and t.payer_id == "42"
    assert t.is_incoming_usdt
    assert not parse_txn({"transactionId": "x", "amount": "-5", "currency": "USDT"}).is_incoming_usdt
    refund = {"transactionId": "x", "amount": "5", "currency": "USDT", "orderType": "PAY_REFUND"}
    assert not parse_txn(refund).is_incoming_usdt
    assert parse_txn({"amount": "5"}) is None  # thiếu transactionId
    assert not txn("10.035").exact_cents and txn("10.035").cents == 1003


async def test_config_validation(session):
    with pytest.raises(crypto_pay.CryptoPayError):
        await crypto_pay.update_config(session, enabled=True, pay_id="", rate=RATE)
    with pytest.raises(crypto_pay.CryptoPayError):
        await crypto_pay.update_config(session, enabled=False, pay_id="abc", rate=RATE)
    with pytest.raises(crypto_pay.CryptoPayError):
        await crypto_pay.update_config(session, enabled=False, pay_id="", rate=10)
    cfg = await enable(session)
    assert cfg["enabled"] and cfg["since_ms"] > 0
    again = await enable(session, rate=26_000)
    assert again["since_ms"] == cfg["since_ms"]  # đang bật: giữ mốc
    off = await crypto_pay.update_config(session, enabled=False, pay_id="123456789", rate=26_000)
    assert off["since_ms"] == 0
    settings = Settings(_env_file=None, bot_token="1:x", stock_encryption_key="k")
    assert not crypto_pay.is_ready(settings, cfg)  # thiếu API key
    keyed = Settings(
        _env_file=None, bot_token="1:x", stock_encryption_key="k", binance_api_key="a", binance_api_secret="b"
    )
    assert crypto_pay.is_ready(keyed, cfg)


async def test_topup_unique_amounts_and_exact_match(session):
    cfg = await enable(session)
    for uid in (1, 2, 3):
        await make_user(session, user_id=uid)
    a = await crypto_pay.create_topup_invoice(session, 1, 1000, cfg, 15)
    b = await crypto_pay.create_topup_invoice(session, 2, 1000, cfg, 15)
    assert (a.usdt_cents, b.usdt_cents) == (1000, 1001)  # trùng giá -> +0.01
    assert b.amount_vnd == crypto_pay.cents_to_vnd(1001, RATE)
    # user 1 tạo lại hóa đơn: hóa đơn cũ bị hủy, nhả số 10.00
    a2 = await crypto_pay.create_topup_invoice(session, 1, 1000, cfg, 15)
    assert a2.usdt_cents == 1000
    a_id, a2_id, b_id = a.id, a2.id, b.id

    out = await crypto_pay.process_txn(session, txn("10.01", tid="T-b"), cfg, prefix="NAP")
    assert out.result.status == ProcessStatus.CREDITED and out.result.user_id == 2
    assert out.result.payment.amount == 250_250 and out.invoice.id == b_id and out.invoice.status == "paid"
    dup = await crypto_pay.process_txn(session, txn("10.01", tid="T-b"), cfg, prefix="NAP")
    assert dup.result.status == ProcessStatus.DUPLICATE

    out = await crypto_pay.process_txn(session, txn("10.00", tid="T-a"), cfg, prefix="NAP")
    assert out.invoice.id == a2_id and out.result.user_id == 1  # hóa đơn đang mở ưu tiên hơn hóa đơn đã hủy
    assert (await session.get(CryptoInvoice, a_id)).status == "cancelled"
    user = await session.get(User, 1, populate_existing=True)
    assert user.balance == 250_000


async def test_note_match_wrong_amount_and_unmatched(session):
    cfg = await enable(session)
    await make_user(session, user_id=7)
    inv = await crypto_pay.create_topup_invoice(session, 7, 2000, cfg, 15)
    code = inv.code
    # chuyển sai số tiền nhưng có ghi chú mã hóa đơn -> vẫn khớp, quy đổi theo số thực nhận
    out = await crypto_pay.process_txn(session, txn("15.5", tid="T-n", note=f"hi {code.lower()}"), cfg, prefix="NAP")
    assert out.result.status == ProcessStatus.CREDITED and out.result.payment.amount == 387_500
    assert out.invoice.paid_cents == 1550

    # không khớp gì -> chờ admin gán tay (quy đổi theo tỷ giá hiện tại)
    out = await crypto_pay.process_txn(session, txn("3.33", tid="T-u"), cfg, prefix="NAP")
    assert out.result.status == ProcessStatus.UNMATCHED and out.invoice is None
    pay = (await session.execute(select(Payment).where(Payment.provider_txn_id == "T-u"))).scalar_one()
    assert pay.status == PaymentStatus.PENDING and pay.amount == 83_250 and "3.33 USDT" in pay.content

    assert await crypto_pay.process_txn(session, txn("50", tid="T-bnb", currency="BNB"), cfg, prefix="NAP") is None
    # quá hạn + quá thời gian ân hạn -> không khớp theo số tiền
    inv2 = await crypto_pay.create_topup_invoice(session, 7, 4200, cfg, 15)
    late = datetime.now(UTC) + timedelta(minutes=15) + crypto_pay.LATE_GRACE + timedelta(minutes=5)
    out = await crypto_pay.process_txn(session, txn("42.00", tid="T-late", when=late), cfg, prefix="NAP")
    assert out.result.status == ProcessStatus.UNMATCHED
    assert (await session.get(CryptoInvoice, inv2.id)).status == "pending"


async def test_order_paid_with_usdt(session):
    cfg = await enable(session)
    product = await make_product(session, price=100_000, stock=3)
    await make_user(session, user_id=55)
    awaiting = await order_service.create_awaiting_order(session, 55, product.id, 2, hold_minutes=15)
    order_id = awaiting.order.id
    inv = await crypto_pay.invoice_for_order(session, awaiting.order, cfg)
    assert inv.usdt_cents == 800 and inv.amount_vnd == 200_000 and inv.purpose == "order"
    assert (await crypto_pay.invoice_for_order(session, awaiting.order, cfg)).id == inv.id  # dùng lại
    assert (await crypto_pay.latest_for_order(session, order_id)).id == inv.id

    out = await crypto_pay.process_txn(session, txn("8.00", tid="T-o"), cfg, prefix="NAP")
    assert out.result.order_paid and len(out.result.items) == 2
    order = await OrderRepo(session).get(order_id)
    assert order.status == OrderStatus.COMPLETED
    assert "Binance Pay 8 USDT" in out.result.payment.content


class FakeClient:
    def __init__(self, txns=None, error=None):
        self.txns, self.error, self.calls = txns or [], error, []

    async def pay_transactions(self, start_ms=None, limit=100):
        self.calls.append(start_ms)
        if self.error:
            raise BinanceError(self.error)
        return self.txns


async def test_poll_once(sessionmaker, session):
    settings = Settings(
        _env_file=None, bot_token="1:x", stock_encryption_key="k", binance_api_key="a", binance_api_secret="b"
    )
    notifier = FakeNotifier()
    crypto_flow._last_ok_ms = 0
    assert await crypto_flow.poll_once(sessionmaker, settings, notifier, FakeClient()) == 0  # chưa bật
    cfg = await enable(session)
    await make_user(session, user_id=9)
    inv = await crypto_pay.create_topup_invoice(session, 9, 500, cfg, 15)
    old = txn("5.00", tid="old", when=datetime.now(UTC) - timedelta(days=2))  # trước lúc bật -> bỏ qua
    client = FakeClient([txn("5.00", tid="new"), old, txn("1", tid="out", currency="BTC")])
    assert await crypto_flow.poll_once(sessionmaker, settings, notifier, client) == 1
    assert client.calls[0] >= cfg["since_ms"]
    assert notifier.user_msgs and notifier.user_msgs[0][0] == 9 and "Nạp thành công" in notifier.user_msgs[0][1]
    assert (await session.get(CryptoInvoice, inv.id, populate_existing=True)).status == "paid"
    assert await crypto_flow.poll_once(sessionmaker, settings, notifier, client) == 0  # không ghi lại
    await crypto_flow.poll_once(sessionmaker, settings, notifier, FakeClient(error="API key sai"))
    assert crypto_flow.STATUS["last_error"] == "API key sai"


async def test_admin_api(client):
    await login(client)
    data = await (await client.get("/api/admin/binance")).json()
    assert data["enabled"] is False and data["keys_configured"] is False and data["invoices"] == []
    resp = await client.put("/api/admin/binance", json={"enabled": True, "pay_id": "", "rate": 25000}, headers=H)
    assert resp.status == 400
    body = {"enabled": True, "pay_id": "123456789", "rate": 25500}
    resp = await client.put("/api/admin/binance", json=body, headers=H)
    data = await resp.json()
    assert data["enabled"] and data["rate"] == 25500 and data["ready"] is False  # chưa có API key
    data = await (await client.post("/api/admin/binance/poll", headers=H)).json()
    assert data["new"] == 0
