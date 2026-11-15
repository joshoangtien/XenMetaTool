from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.shop.db.base import Base, TimestampMixin, str_enum
from app.modules.shop.db.models.enums import ClaimStatus, OrderStatus, WarrantyUnit


class Order(TimestampMixin, Base):
    __tablename__ = "shop_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("shop_customers.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("shop_products.id", ondelete="SET NULL"))
    # Lưu lại tên sản phẩm tại thời điểm mua (sản phẩm có thể bị sửa/xóa sau này)
    product_name: Mapped[str] = mapped_column(String(256))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[int] = mapped_column(BigInteger)
    discount: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    total: Mapped[int] = mapped_column(BigInteger)
    coupon_code: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[OrderStatus] = mapped_column(str_enum(OrderStatus), index=True)
    note: Mapped[str | None] = mapped_column(Text)  # ghi chú của admin / nội dung giao tay
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Hạn giữ hàng của đơn chờ chuyển khoản
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Bảo hành chốt tại lúc mua; warranty_until tính khi giao hàng (None + LIFETIME = trọn đời)
    warranty_unit: Mapped[WarrantyUnit] = mapped_column(
        str_enum(WarrantyUnit), default=WarrantyUnit.NONE, server_default=WarrantyUnit.NONE.value
    )
    warranty_value: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    warranty_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WarrantyClaim(TimestampMixin, Base):
    """Yêu cầu bảo hành của khách cho 1 đơn."""

    __tablename__ = "shop_warranty_claims"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("shop_orders.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("shop_customers.id", ondelete="CASCADE"), index=True)
    reason: Mapped[str] = mapped_column(Text)
    photo_file_id: Mapped[str | None] = mapped_column(String(256))  # ảnh lỗi khách gửi (Telegram file_id)
    status: Mapped[ClaimStatus] = mapped_column(
        str_enum(ClaimStatus), default=ClaimStatus.OPEN, server_default=ClaimStatus.OPEN.value, index=True
    )
    resolution: Mapped[str | None] = mapped_column(Text)  # ghi chú admin / nội dung hàng thay thế
    refund_amount: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    resolved_by: Mapped[int | None] = mapped_column(BigInteger)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
