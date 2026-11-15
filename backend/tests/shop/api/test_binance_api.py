"""Bản FastAPI (/api/shop) của các test web trong tests/shop/test_binance.py."""

from datetime import UTC, datetime
from decimal import Decimal

from app.modules.shop.services import crypto_pay
from app.modules.shop.services.payment.binance import BinanceError, PayTxn
from tests.shop.api.helpers import H, login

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


class FakeClient:
    def __init__(self, txns=None, error=None):
        self.txns, self.error, self.calls = txns or [], error, []

    async def pay_transactions(self, start_ms=None, limit=100):
        self.calls.append(start_ms)
        if self.error:
            raise BinanceError(self.error)
        return self.txns


async def test_admin_api(client):
    await login(client)
    data = await (await client.get("/api/shop/binance")).json()
    assert data["enabled"] is False and data["keys_configured"] is False and data["invoices"] == []
    resp = await client.put("/api/shop/binance", json={"enabled": True, "pay_id": "", "rate": 25000}, headers=H)
    assert resp.status == 400
    body = {"enabled": True, "pay_id": "123456789", "rate": 25500}
    resp = await client.put("/api/shop/binance", json=body, headers=H)
    data = await resp.json()
    assert data["enabled"] and data["rate"] == 25500 and data["ready"] is False  # chưa có API key
    data = await (await client.post("/api/shop/binance/poll", headers=H)).json()
    assert data["new"] == 0
