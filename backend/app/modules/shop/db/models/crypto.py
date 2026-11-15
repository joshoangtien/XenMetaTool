from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.shop.db.base import Base, TimestampMixin


class CryptoInvoice(TimestampMixin, Base):
    """Hóa đơn thanh toán USDT qua Binance Pay (tài khoản cá nhân).

    Khách chuyển ĐÚNG `usdt_cents` (số USDT × 100, mỗi hóa đơn đang mở một số riêng) tới Pay ID của shop,
    có thể kèm ghi chú `code`. Bot đọc lịch sử Binance Pay để khớp rồi đưa qua luồng nạp tiền chung.
    """

    __tablename__ = "shop_crypto_invoices"
    __table_args__ = (Index("ix_shop_crypto_invoices_cents_expires", "usdt_cents", "expires_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)  # ghi chú cho khách, vd "BP7K2QX"
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("shop_customers.id", ondelete="CASCADE"), index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("shop_orders.id", ondelete="SET NULL"), index=True)
    purpose: Mapped[str] = mapped_column(String(16))  # "topup" | "order"
    usdt_cents: Mapped[int] = mapped_column(Integer)
    rate: Mapped[int] = mapped_column(Integer)  # VND cho 1 USDT lúc tạo hóa đơn
    amount_vnd: Mapped[int] = mapped_column(BigInteger)  # số VND cộng ví / tổng tiền đơn khi trả đúng số USDT
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | paid | cancelled
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    txn_id: Mapped[str | None] = mapped_column(String(128), unique=True)
    paid_cents: Mapped[int | None] = mapped_column(Integer)
