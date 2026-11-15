from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.shop.db.base import Base, TimestampMixin, str_enum
from app.modules.shop.db.models.enums import PaymentStatus, TransactionType


class Transaction(TimestampMixin, Base):
    """Sổ cái ví: mọi thay đổi số dư đều có đúng một dòng ở đây."""

    __tablename__ = "shop_transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("shop_customers.id", ondelete="CASCADE"), index=True)
    amount: Mapped[int] = mapped_column(BigInteger)  # dương = cộng, âm = trừ
    balance_after: Mapped[int] = mapped_column(BigInteger)
    type: Mapped[TransactionType] = mapped_column(str_enum(TransactionType))
    ref: Mapped[str | None] = mapped_column(String(64))  # vd "order:12", "payment:5"
    note: Mapped[str | None] = mapped_column(String(256))


class Payment(TimestampMixin, Base):
    """Giao dịch nạp tiền nhận từ cổng thanh toán."""

    __tablename__ = "shop_payments"
    __table_args__ = (UniqueConstraint("provider", "provider_txn_id", name="uq_shop_payments_provider_txn"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("shop_customers.id", ondelete="SET NULL"), index=True
    )
    provider: Mapped[str] = mapped_column(String(32))
    provider_txn_id: Mapped[str] = mapped_column(String(128))
    amount: Mapped[int] = mapped_column(BigInteger)
    content: Mapped[str] = mapped_column(String(512), default="")
    status: Mapped[PaymentStatus] = mapped_column(str_enum(PaymentStatus))
    raw: Mapped[dict | None] = mapped_column(JSON)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
