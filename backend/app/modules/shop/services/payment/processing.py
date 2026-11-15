import enum
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import Order, OrderStatus, Payment, PaymentStatus, Product, StockItem, TransactionType
from app.modules.shop.db.repositories import UserRepo
from app.modules.shop.services import events as events_service
from app.modules.shop.services import order as order_service
from app.modules.shop.services import referral as referral_service
from app.modules.shop.services import wallet
from app.modules.shop.services.errors import OrderStateError
from app.modules.shop.services.payment.base import PaymentEvent


class ProcessStatus(enum.StrEnum):
    CREDITED = "credited"
    DUPLICATE = "duplicate"
    UNMATCHED = "unmatched"  # không xác định được user -> chờ admin gán tay


@dataclass
class ProcessResult:
    status: ProcessStatus
    payment: Payment | None = None
    user_id: int | None = None
    balance_after: int | None = None
    referrer_id: int | None = None
    referral_bonus: int = 0
    event_bonus: int = 0
    # Thanh toán theo mã đơn (chuyển khoản QR từng đơn)
    order: Order | None = None
    order_paid: bool = False
    order_short: int = 0  # còn thiếu bao nhiêu (đơn vẫn chờ)
    items: list[StockItem] = field(default_factory=list)
    remaining_stock: int | None = None
    product: Product | None = None


def extract_user_id(content: str, prefix: str) -> int | None:
    match = re.search(rf"{re.escape(prefix)}\s*(\d{{5,15}})", content, flags=re.IGNORECASE)
    return int(match.group(1)) if match else None


async def _credit(session: AsyncSession, payment: Payment, user_id: int, referral_percent: int) -> ProcessResult:
    tx = await wallet.change_balance(
        session, user_id, payment.amount, TransactionType.TOPUP, ref=f"payment:{payment.id}", note=payment.provider
    )
    payment.user_id = user_id
    payment.status = PaymentStatus.SUCCESS
    payment.paid_at = datetime.now(UTC)
    result = ProcessResult(ProcessStatus.CREDITED, payment, user_id, tx.balance_after)

    bonus_pct = await events_service.topup_bonus_percent(session)
    event_bonus = payment.amount * bonus_pct // 100
    if event_bonus > 0:
        bonus_tx = await wallet.change_balance(
            session,
            user_id,
            event_bonus,
            TransactionType.EVENT_BONUS,
            ref=f"payment:{payment.id}",
            note=f"Khuyến mãi nạp +{bonus_pct}%",
        )
        result.event_bonus = event_bonus
        result.balance_after = bonus_tx.balance_after

    user = await UserRepo(session).get(user_id)
    if user is not None:
        paid = await referral_service.credit_topup_commission(
            session, user, payment.amount, payment.id, referral_percent
        )
        if paid:
            result.referrer_id, result.referral_bonus = paid
    return result


async def _try_settle(session: AsyncSession, order: Order, result: ProcessResult) -> None:
    result.order = order
    if order.status != OrderStatus.AWAITING_PAYMENT:
        return  # đơn đã hết hạn/hủy/đã trả: tiền nằm lại trong ví
    balance = result.balance_after or 0
    if balance < order.total:
        result.order_short = order.total - balance
        return
    purchase = await order_service.settle_locked_order(session, order)
    result.order_paid = True
    result.items = purchase.items
    result.remaining_stock = purchase.remaining_stock
    result.product = purchase.product
    result.balance_after = balance - order.total


async def process_payment(
    session: AsyncSession,
    event: PaymentEvent,
    *,
    prefix: str,
    referral_percent: int = 0,
    user_hint: int | None = None,
) -> ProcessResult:
    """Ghi nhận giao dịch nạp tiền. Idempotent theo (provider, txn_id). Tự commit.
    user_hint: cổng đã biết chắc người nạp (vd hóa đơn Binance Pay) -> không cần đọc từ nội dung."""
    existing = await session.execute(
        select(Payment.id).where(Payment.provider == event.provider, Payment.provider_txn_id == event.txn_id)
    )
    if existing.first() is not None:
        return ProcessResult(ProcessStatus.DUPLICATE)

    user_id = user_hint if user_hint is not None else extract_user_id(event.content, prefix)
    if user_id is not None and await UserRepo(session).get(user_id) is None:
        user_id = None
    has_order_code = bool(order_service.ORDER_CODE_RE.search(event.content.upper()))

    payment = Payment(
        provider=event.provider,
        provider_txn_id=event.txn_id,
        amount=event.amount,
        content=event.content[:512],
        status=PaymentStatus.PENDING,
        raw=event.raw,
    )
    try:
        session.add(payment)
        await session.flush()  # unique constraint chặn webhook gửi trùng đồng thời
        order = await order_service.find_order_for_payment(session, event.content) if has_order_code else None
        if order is not None:
            user_id = order.user_id
        if user_id is None:
            result = ProcessResult(ProcessStatus.UNMATCHED, payment)
        else:
            # Tiền luôn đi qua ví (để có sổ cái + giữ phần dư), rồi mới chốt đơn nếu đủ
            result = await _credit(session, payment, user_id, referral_percent)
            if order is not None:
                await _try_settle(session, order, result)
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return ProcessResult(ProcessStatus.DUPLICATE)
    except Exception:
        await session.rollback()
        raise
    if result.order_paid and result.order is not None:
        # Hoa hồng theo đơn: transaction riêng sau khi đơn đã chốt
        paid = await order_service._reward_referrer(session, result.order.id, referral_percent)
        if paid:
            result.referrer_id, result.referral_bonus = paid
    return result


async def assign_payment(
    session: AsyncSession, payment_id: int, user_id: int, *, referral_percent: int = 0
) -> ProcessResult:
    """Admin gán tay một giao dịch không khớp nội dung cho user."""
    try:
        stmt = (
            select(Payment).where(Payment.id == payment_id).with_for_update().execution_options(populate_existing=True)
        )
        payment = (await session.execute(stmt)).scalar_one_or_none()
        if payment is None:
            raise OrderStateError("Không tìm thấy giao dịch")
        if payment.status != PaymentStatus.PENDING:
            raise OrderStateError("Giao dịch đã được xử lý")
        result = await _credit(session, payment, user_id, referral_percent)
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return result


async def list_unmatched(session: AsyncSession, limit: int = 20) -> list[Payment]:
    stmt = select(Payment).where(Payment.status == PaymentStatus.PENDING).order_by(Payment.id.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars())
