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
    # Tài khoản XenMetaTool đã liên kết (user.id). Không đặt FK: bảng user thuộc metadata khác;
    # user bị xóa thì coi như chưa liên kết.
    xenmeta_user_id: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)


class LinkToken(Base):
    """Mã liên kết 1 lần: web tạo (deep link t.me/<bot>?start=link_<mã>), bot tiêu thụ. Chỉ lưu SHA-256."""

    __tablename__ = "shop_link_tokens"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    xenmeta_user_id: Mapped[str] = mapped_column(String(32), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
