from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, String, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.shop.db.base import Base, TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "shop_customers"

    # Dùng luôn Telegram user id làm khóa chính
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    username: Mapped[str | None] = mapped_column(String(64))
    full_name: Mapped[str] = mapped_column(String(256), default="")
    balance: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    language: Mapped[str] = mapped_column(String(8), default="vi", server_default="vi")
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    referrer_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("shop_customers.id", ondelete="SET NULL"))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
