from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.shop.db.base import Base, TimestampMixin


class Coupon(TimestampMixin, Base):
    __tablename__ = "shop_coupons"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    percent: Mapped[int] = mapped_column(Integer)  # 1..100
    max_uses: Mapped[int | None] = mapped_column(Integer)  # None = không giới hạn
    used_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Mã cá nhân (vd mã chào mừng của người được giới thiệu): chỉ user này dùng được
    owner_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("shop_customers.id", ondelete="CASCADE"), index=True
    )


class CouponUsage(TimestampMixin, Base):
    __tablename__ = "shop_coupon_usages"
    __table_args__ = (UniqueConstraint("coupon_id", "user_id", name="uq_shop_coupon_usages_coupon_user"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    coupon_id: Mapped[int] = mapped_column(ForeignKey("shop_coupons.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("shop_customers.id", ondelete="CASCADE"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("shop_orders.id", ondelete="SET NULL"))
