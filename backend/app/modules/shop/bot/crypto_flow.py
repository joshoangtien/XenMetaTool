"""Vòng nền đọc lịch sử Binance Pay và báo khách khi nhận được USDT."""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.shop.bot.order_flow import notify_payment_result
from app.modules.shop.config import Settings
from app.modules.shop.services import crypto_pay
from app.modules.shop.services.notification import Notifier
from app.modules.shop.services.payment.binance import BinanceError, BinancePayClient
from app.modules.shop.services.payment.processing import ProcessStatus

#: Trạng thái lần đọc gần nhất (hiện trên web admin)
STATUS: dict[str, object] = {"last_poll_at": None, "last_ok_at": None, "last_error": None, "matched": 0}
_poll_lock = asyncio.Lock()
_last_ok_ms = 0
_OVERLAP_MS = 10 * 60 * 1000  # đọc chồng 10 phút với lần trước, phòng giao dịch Binance ghi nhận trễ
_FIRST_LOOKBACK_MS = 24 * 3600 * 1000


def make_client(settings: Settings) -> BinancePayClient | None:
    if not settings.binance_keys_configured:
        return None
    return BinancePayClient(
        settings.binance_api_key.get_secret_value(),
        settings.binance_api_secret.get_secret_value(),
        settings.binance_api_base,
    )


async def poll_once(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
    notifier: Notifier,
    client: BinancePayClient | None = None,
) -> int:
    """Đọc 1 lượt. Trả về số giao dịch mới được ghi nhận (khớp + chưa khớp)."""
    global _last_ok_ms
    async with sessionmaker() as session:
        cfg = await crypto_pay.get_config(session)
    if not crypto_pay.is_ready(settings, cfg):
        return 0
    client = client or make_client(settings)
    if client is None:
        return 0
    async with _poll_lock:
        now_ms = int(time.time() * 1000)
        STATUS["last_poll_at"] = datetime.now(UTC).isoformat()
        since = int(cfg.get("since_ms") or 0)
        start = max(since, (_last_ok_ms - _OVERLAP_MS) if _last_ok_ms else now_ms - _FIRST_LOOKBACK_MS)
        try:
            txns = await client.pay_transactions(start_ms=start)
        except BinanceError as exc:
            STATUS["last_error"] = str(exc)
            logger.warning("Binance Pay: {}", exc)
            return 0
        STATUS["last_error"] = None
        STATUS["last_ok_at"] = datetime.now(UTC).isoformat()
        _last_ok_ms = now_ms
        count = 0
        for txn in sorted(txns, key=lambda t: t.time_ms):
            if txn.time_ms and txn.time_ms < since:
                continue
            async with sessionmaker() as session:
                outcome = await crypto_pay.process_txn(
                    session, txn, cfg, prefix=settings.topup_prefix, referral_percent=settings.referral_percent
                )
            if outcome is None or outcome.result.status == ProcessStatus.DUPLICATE:
                continue
            count += 1
            logger.info(
                "Binance Pay {} {} USDT -> {} (hóa đơn {})",
                txn.txn_id,
                txn.amount,
                outcome.result.status.value,
                outcome.invoice.code if outcome.invoice else "-",
            )
            await notify_payment_result(notifier, settings, outcome.result)
        STATUS["matched"] = int(STATUS["matched"] or 0) + count
        return count


async def poll_loop(sessionmaker: async_sessionmaker[AsyncSession], settings: Settings, notifier: Notifier) -> None:
    while True:
        try:
            await poll_once(sessionmaker, settings, notifier)
        except Exception:  # noqa: BLE001
            logger.exception("Lỗi khi đọc Binance Pay")
        await asyncio.sleep(settings.binance_poll_seconds)
