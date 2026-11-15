"""Đọc lịch sử Binance Pay của tài khoản cá nhân (SAPI GET /sapi/v1/pay/transactions).

Dùng API key CHỈ ĐỌC (Enable Reading). Ký HMAC-SHA256 trên query string như mọi endpoint SAPI USER_DATA.
Parser chịu được thiếu trường / tên trường khác nhau giữa các phiên bản API (ghi chú: note/remark/memo).
"""

from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass, field
from decimal import ROUND_DOWN, Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlencode

import aiohttp

PAY_HISTORY_PATH = "/sapi/v1/pay/transactions"
#: Giao dịch hoàn tiền / hoàn hộp quà: không phải khách trả tiền
_REFUND_TYPES = {"PAY_REFUND", "CRYPTO_BOX_RF", "C2C_HOLDING_RF"}


class BinanceError(Exception):
    pass


@dataclass(frozen=True)
class PayTxn:
    txn_id: str
    time_ms: int
    amount: Decimal
    currency: str
    order_type: str
    note: str = ""
    payer_name: str = ""
    payer_id: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def is_incoming_usdt(self) -> bool:
        return self.currency == "USDT" and self.amount > 0 and self.order_type not in _REFUND_TYPES

    @property
    def cents(self) -> int:
        """Số USDT × 100, làm tròn xuống (10.035 -> 1003)."""
        return int((self.amount * 100).to_integral_value(rounding=ROUND_DOWN))

    @property
    def exact_cents(self) -> bool:
        """Số tiền có đúng tối đa 2 chữ số lẻ (khớp được theo số tiền)."""
        return self.amount == Decimal(self.cents) / 100


def sign(query: str, secret: str) -> str:
    return hmac.new(secret.encode(), query.encode(), hashlib.sha256).hexdigest()


def parse_txn(item: dict[str, Any]) -> PayTxn | None:
    try:
        amount = Decimal(str(item.get("amount", "0")))
        txn_id = str(item["transactionId"])
        time_ms = int(item.get("transactionTime") or 0)
    except (KeyError, InvalidOperation, TypeError, ValueError):
        return None
    payer = item.get("payerInfo") if isinstance(item.get("payerInfo"), dict) else {}
    note = next((str(item[k]) for k in ("note", "remark", "memo") if item.get(k)), "")
    return PayTxn(
        txn_id=txn_id,
        time_ms=time_ms,
        amount=amount,
        currency=str(item.get("currency") or "").upper(),
        order_type=str(item.get("orderType") or ""),
        note=note[:200],
        payer_name=str(payer.get("name") or "")[:64],
        payer_id=str(payer.get("binanceId") or payer.get("accountId") or "")[:32],
        raw=item,
    )


class BinancePayClient:
    def __init__(self, api_key: str, api_secret: str, base_url: str = "https://api.binance.com") -> None:
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = base_url.rstrip("/")

    async def pay_transactions(self, start_ms: int | None = None, limit: int = 100) -> list[PayTxn]:
        params: dict[str, Any] = {"limit": limit, "recvWindow": 10_000, "timestamp": int(time.time() * 1000)}
        if start_ms:
            params["startTime"] = start_ms
        query = urlencode(params)
        url = f"{self.base_url}{PAY_HISTORY_PATH}?{query}&signature={sign(query, self.api_secret)}"
        timeout = aiohttp.ClientTimeout(total=15)
        try:
            async with (
                aiohttp.ClientSession(timeout=timeout) as http,
                http.get(url, headers={"X-MBX-APIKEY": self.api_key}) as resp,
            ):
                try:
                    data = await resp.json(content_type=None)
                except ValueError as exc:
                    raise BinanceError(f"Binance trả về dữ liệu không đọc được (HTTP {resp.status})") from exc
                if resp.status != 200:
                    raise BinanceError(_error_message(data, resp.status))
        except aiohttp.ClientError as exc:
            raise BinanceError(f"Không kết nối được Binance: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("data"), list):
            raise BinanceError(_error_message(data, 200))
        return [t for t in (parse_txn(i) for i in data["data"] if isinstance(i, dict)) if t is not None]


def _error_message(data: Any, status: int) -> str:
    if isinstance(data, dict):
        msg = data.get("msg") or data.get("message") or ""
        code = data.get("code", "")
        if str(code) in ("-2015", "-2014", "-1022"):
            return f"API key/secret sai hoặc IP chưa được phép ({code}: {msg})"
        if msg:
            return f"Binance lỗi {code}: {msg}"
    return f"Binance lỗi HTTP {status}"
