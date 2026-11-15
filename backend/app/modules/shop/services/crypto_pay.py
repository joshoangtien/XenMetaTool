"""Thanh toán USDT qua Binance Pay (tài khoản cá nhân).

Luồng: tạo hóa đơn với một số USDT riêng (2 chữ số lẻ, không trùng hóa đơn đang mở) + mã ghi chú.
Vòng nền đọc lịch sử Binance Pay, khớp giao dịch (theo mã ghi chú, rồi theo đúng số tiền), quy ra VND theo
tỷ giá đã chốt lúc tạo hóa đơn và đưa vào luồng nạp tiền chung (`process_payment`): cộng ví, khuyến mãi nạp,
hoa hồng giới thiệu, chốt đơn… giống hệt chuyển khoản ngân hàng. Không khớp được -> "chưa khớp" để admin gán tay.
"""

from __future__ import annotations

import asyncio
import re
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.config import Settings
from app.modules.shop.db.models import CryptoInvoice, Order
from app.modules.shop.services.errors import ServiceError
from app.modules.shop.services.payment.base import PaymentEvent
from app.modules.shop.services.payment.binance import PayTxn
from app.modules.shop.services.payment.processing import ProcessResult, ProcessStatus, process_payment
from app.modules.shop.services.settings_store import get_setting, set_setting

PROVIDER = "binance"
SETTING_KEY = "binance_pay"
DEFAULT_CONFIG: dict[str, Any] = {"enabled": False, "pay_id": "", "rate": 26_000, "since_ms": 0}
#: Khách chuyển trễ sau hạn hóa đơn vẫn được khớp trong khoảng này (đơn hết giữ hàng thì tiền vào ví)
LATE_GRACE = timedelta(minutes=30)
MIN_TOPUP_CENTS = 100  # 1 USDT
MAX_TOPUP_CENTS = 1_000_000  # 10.000 USDT
CODE_RE = re.compile(r"BP[2-9A-HJ-NP-Z]{5}")
_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_alloc_lock = asyncio.Lock()


class CryptoPayError(ServiceError):
    pass


# ---------------- cấu hình ----------------


async def get_config(session: AsyncSession) -> dict[str, Any]:
    return await get_setting(session, SETTING_KEY, DEFAULT_CONFIG)


async def update_config(session: AsyncSession, *, enabled: bool, pay_id: str, rate: int) -> dict[str, Any]:
    pay_id = pay_id.strip()
    if pay_id and not re.fullmatch(r"\d{4,20}", pay_id):
        raise CryptoPayError("Binance Pay ID chỉ gồm chữ số (xem trong Binance → Pay → Nhận tiền)")
    if not 1_000 <= rate <= 1_000_000:
        raise CryptoPayError("Tỷ giá phải từ 1.000 đến 1.000.000 đ cho 1 USDT")
    if enabled and not pay_id:
        raise CryptoPayError("Nhập Binance Pay ID trước khi bật")
    cfg = await get_config(session)
    # Chỉ đọc giao dịch từ lúc bật: không kéo cả lịch sử cũ vào mục "chưa khớp"
    since_ms = cfg["since_ms"] if cfg["enabled"] and cfg["since_ms"] else int(time.time() * 1000)
    cfg = {"enabled": enabled, "pay_id": pay_id, "rate": rate, "since_ms": since_ms if enabled else 0}
    await set_setting(session, SETTING_KEY, cfg)
    await session.commit()
    return cfg


def is_ready(settings: Settings, cfg: dict[str, Any]) -> bool:
    return bool(settings.binance_keys_configured and cfg.get("enabled") and cfg.get("pay_id") and cfg.get("rate"))


# ---------------- tiền ----------------


def fmt_usdt(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"


def parse_usdt(text: str) -> int | None:
    """'12.5' / '12,5' / '12' -> cents. None nếu không hợp lệ hoặc quá 2 chữ số lẻ."""
    raw = text.strip().replace(",", ".").removesuffix("USDT").removesuffix("usdt").strip()
    if not re.fullmatch(r"\d{1,7}(\.\d{1,2})?", raw):
        return None
    whole, _, frac = raw.partition(".")
    return int(whole) * 100 + int((frac + "00")[:2])


def vnd_to_cents(vnd: int, rate: int) -> int:
    return -(-vnd * 100 // rate)  # làm tròn lên: khách không trả thiếu


def cents_to_vnd(cents: int, rate: int) -> int:
    return cents * rate // 100


# ---------------- hóa đơn ----------------


def _new_code() -> str:
    return "BP" + "".join(secrets.choice(_CODE_ALPHABET) for _ in range(5))


async def _taken_cents(session: AsyncSession, now: datetime) -> set[int]:
    stmt = select(CryptoInvoice.usdt_cents).where(
        CryptoInvoice.status == "pending", CryptoInvoice.expires_at > now - LATE_GRACE
    )
    return set((await session.execute(stmt)).scalars())


async def _allocate(session: AsyncSession, base_cents: int, now: datetime) -> int:
    taken = await _taken_cents(session, now)
    for bump in range(200):  # cùng lúc có nhiều hóa đơn cùng giá: cộng thêm 0.01 cho tới khi không trùng
        if base_cents + bump not in taken:
            return base_cents + bump
    raise CryptoPayError("Đang có quá nhiều hóa đơn USDT chờ thanh toán, thử lại sau ít phút")


async def create_topup_invoice(
    session: AsyncSession, user_id: int, cents: int, cfg: dict[str, Any], hold_minutes: int
) -> CryptoInvoice:
    if not MIN_TOPUP_CENTS <= cents <= MAX_TOPUP_CENTS:
        raise CryptoPayError(f"Số USDT nạp từ {fmt_usdt(MIN_TOPUP_CENTS)} đến {fmt_usdt(MAX_TOPUP_CENTS)}")
    rate = int(cfg["rate"])
    now = datetime.now(UTC)
    async with _alloc_lock:
        try:
            # Mỗi người chỉ giữ 1 hóa đơn nạp đang mở: hủy cái cũ để nhả số tiền
            await session.execute(
                update(CryptoInvoice)
                .where(
                    CryptoInvoice.user_id == user_id,
                    CryptoInvoice.purpose == "topup",
                    CryptoInvoice.status == "pending",
                )
                .values(status="cancelled")
            )
            final = await _allocate(session, cents, now)
            invoice = CryptoInvoice(
                code=_new_code(),
                user_id=user_id,
                purpose="topup",
                usdt_cents=final,
                rate=rate,
                amount_vnd=cents_to_vnd(final, rate),
                status="pending",
                expires_at=now + timedelta(minutes=hold_minutes),
            )
            session.add(invoice)
            await session.commit()
        except Exception:
            await session.rollback()
            raise
    return invoice


async def invoice_for_order(session: AsyncSession, order: Order, cfg: dict[str, Any]) -> CryptoInvoice:
    """Hóa đơn USDT cho đơn đang chờ thanh toán (tạo mới hoặc dùng lại cái đang mở)."""
    existing = (
        await session.execute(
            select(CryptoInvoice)
            .where(CryptoInvoice.order_id == order.id, CryptoInvoice.status == "pending")
            .order_by(CryptoInvoice.id.desc())
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    rate = int(cfg["rate"])
    now = datetime.now(UTC)
    async with _alloc_lock:
        try:
            final = await _allocate(session, max(1, vnd_to_cents(order.total, rate)), now)
            invoice = CryptoInvoice(
                code=_new_code(),
                user_id=order.user_id,
                order_id=order.id,
                purpose="order",
                usdt_cents=final,
                rate=rate,
                # trả dư vài cent do tránh trùng số tiền -> phần dư nằm lại trong ví khách
                amount_vnd=max(order.total, cents_to_vnd(final, rate)),
                status="pending",
                expires_at=order.expires_at or now + timedelta(minutes=15),
            )
            session.add(invoice)
            await session.commit()
        except Exception:
            await session.rollback()
            raise
    return invoice


async def latest_for_order(session: AsyncSession, order_id: int) -> CryptoInvoice | None:
    stmt = (
        select(CryptoInvoice)
        .where(CryptoInvoice.order_id == order_id, CryptoInvoice.status == "pending")
        .order_by(CryptoInvoice.id.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def cancel_invoice(session: AsyncSession, invoice_id: int, user_id: int) -> bool:
    res = await session.execute(
        update(CryptoInvoice)
        .where(CryptoInvoice.id == invoice_id, CryptoInvoice.user_id == user_id, CryptoInvoice.status == "pending")
        .values(status="cancelled")
    )
    await session.commit()
    return bool(res.rowcount)


# ---------------- khớp giao dịch ----------------


async def match_invoice(session: AsyncSession, txn: PayTxn) -> CryptoInvoice | None:
    when = datetime.fromtimestamp(txn.time_ms / 1000, UTC) if txn.time_ms else datetime.now(UTC)
    window = (CryptoInvoice.paid_at.is_(None), CryptoInvoice.status.in_(("pending", "cancelled")))
    code = CODE_RE.search(txn.note.upper())
    if code:
        found = (
            await session.execute(select(CryptoInvoice).where(CryptoInvoice.code == code.group(0), *window))
        ).scalar_one_or_none()
        if found is not None:
            return found
    if not txn.exact_cents:
        return None
    stmt = (
        select(CryptoInvoice)
        .where(
            CryptoInvoice.usdt_cents == txn.cents,
            CryptoInvoice.expires_at >= when - LATE_GRACE,
            *window,
        )
        # hóa đơn còn mở ưu tiên hơn hóa đơn khách đã bấm hủy
        .order_by((CryptoInvoice.status == "pending").desc(), CryptoInvoice.id.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


@dataclass
class TxnOutcome:
    result: ProcessResult
    invoice: CryptoInvoice | None


def _who(txn: PayTxn) -> str:
    who = txn.payer_name or "?"
    return f"{who} ({txn.payer_id})" if txn.payer_id else who


async def process_txn(
    session: AsyncSession, txn: PayTxn, cfg: dict[str, Any], *, prefix: str, referral_percent: int = 0
) -> TxnOutcome | None:
    """Ghi nhận 1 giao dịch Binance Pay tiền vào. None nếu không phải USDT vào. Idempotent theo transactionId."""
    if not txn.is_incoming_usdt:
        return None
    invoice = await match_invoice(session, txn)
    amount_txt = f"{txn.amount.normalize():f} USDT"
    if invoice is not None:
        exact = txn.exact_cents and txn.cents == invoice.usdt_cents
        vnd = invoice.amount_vnd if exact else int(txn.amount * invoice.rate)
        if invoice.purpose == "order" and invoice.order_id:
            order = await session.get(Order, invoice.order_id)
            target = order.code if order is not None else f"{prefix}{invoice.user_id}"
        else:
            target = f"{prefix}{invoice.user_id}"
        content = f"{target} Binance Pay {amount_txt} ({invoice.code}) từ {_who(txn)}"
        invoice_id = invoice.id
    else:
        vnd = int(txn.amount * int(cfg["rate"]))
        note = f" · ghi chú: {txn.note}" if txn.note else ""
        content = f"Binance Pay {amount_txt} từ {_who(txn)}{note}"
        invoice_id = None
    event = PaymentEvent(PROVIDER, txn.txn_id, vnd, content[:512], raw={**txn.raw, "_usdt": str(txn.amount)})
    result = await process_payment(
        session,
        event,
        prefix=prefix,
        referral_percent=referral_percent,
        user_hint=invoice.user_id if invoice is not None else None,
    )
    if invoice_id is not None and result.status != ProcessStatus.DUPLICATE:
        await session.execute(
            update(CryptoInvoice)
            .where(CryptoInvoice.id == invoice_id)
            .values(status="paid", paid_at=datetime.now(UTC), txn_id=txn.txn_id, paid_cents=txn.cents)
        )
        await session.commit()
        invoice = await session.get(CryptoInvoice, invoice_id, populate_existing=True)
    return TxnOutcome(result, invoice)


async def recent_invoices(session: AsyncSession, limit: int = 20) -> list[CryptoInvoice]:
    stmt = select(CryptoInvoice).order_by(CryptoInvoice.id.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars())
