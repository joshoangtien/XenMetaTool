from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, false, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modules.shop.db.base import Base, TimestampMixin, str_enum
from app.modules.shop.db.models.enums import DeliveryType, StockStatus, WarrantyUnit
from app.modules.shop.utils.crypto import EncryptedText


class Category(TimestampMixin, Base):
    __tablename__ = "shop_categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Icon trên nút: emoji thường (vd "🎬") hoặc ID custom emoji Telegram (chuỗi số, vd logo Adobe)
    icon: Mapped[str | None] = mapped_column(String(64))
    # Màu nút Telegram: primary (xanh dương) / success (xanh lá) / danger (đỏ); None = mặc định
    button_style: Mapped[str | None] = mapped_column(String(16))

    # Xóa danh mục KHÔNG xóa sản phẩm: DB tự đặt category_id = NULL (sản phẩm thành "không danh mục")
    products: Mapped[list["Product"]] = relationship(back_populates="category", passive_deletes=True)


class Product(TimestampMixin, Base):
    __tablename__ = "shop_products"

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("shop_categories.id", ondelete="SET NULL"), index=True)
    name: Mapped[str] = mapped_column(String(256))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    price: Mapped[int] = mapped_column(BigInteger)
    delivery_type: Mapped[DeliveryType] = mapped_column(
        str_enum(DeliveryType), default=DeliveryType.STOCK, server_default=DeliveryType.STOCK.value
    )
    min_qty: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    max_qty: Mapped[int] = mapped_column(Integer, default=100, server_default="100")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Ghim lên đầu màn hình Mua hàng (trước danh sách danh mục)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # DIGITAL: nội dung giao cho mọi khách. STOCK: nội dung gửi kèm theo hàng (link tải, hướng dẫn...)
    delivery_note: Mapped[str] = mapped_column(Text, default="", server_default="")
    # File giao kèm (lưu trong DATA_DIR/files). file_tg_id: file_id Telegram để gửi lại không cần upload
    file_path: Mapped[str | None] = mapped_column(String(128))
    file_name: Mapped[str | None] = mapped_column(String(256))
    file_size: Mapped[int | None] = mapped_column(BigInteger)
    file_tg_id: Mapped[str | None] = mapped_column(String(256))
    # Mỗi user chỉ được mua 1 lần (hợp với tool/TUT)
    once_per_user: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Bảo hành: đơn vị (none/hour/day/month/year/lifetime) + số lượng đơn vị
    warranty_unit: Mapped[WarrantyUnit] = mapped_column(
        str_enum(WarrantyUnit), default=WarrantyUnit.NONE, server_default=WarrantyUnit.NONE.value
    )
    warranty_value: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    icon: Mapped[str | None] = mapped_column(String(64))
    button_style: Mapped[str | None] = mapped_column(String(16))
    # LICENSE: gói XenMetaTool (pro/business…) và số ngày của key sinh ra; license_days NULL = trọn đời
    license_plan: Mapped[str | None] = mapped_column(String(32))
    license_days: Mapped[int | None] = mapped_column(Integer)

    category: Mapped[Category | None] = relationship(back_populates="products", lazy="joined")

    @property
    def is_sellable(self) -> bool:
        """Đang bán: sản phẩm bật và (không có danh mục hoặc danh mục đang hiện)."""
        return self.is_active and (self.category is None or self.category.is_active)


class StockItem(TimestampMixin, Base):
    __tablename__ = "shop_stock_items"
    __table_args__ = (Index("ix_shop_stock_items_product_status", "product_id", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("shop_products.id", ondelete="CASCADE"))
    content: Mapped[str] = mapped_column(EncryptedText)
    status: Mapped[StockStatus] = mapped_column(
        str_enum(StockStatus), default=StockStatus.AVAILABLE, server_default=StockStatus.AVAILABLE.value
    )
    order_id: Mapped[int | None] = mapped_column(ForeignKey("shop_orders.id", ondelete="SET NULL"), index=True)
    sold_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
