from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.modules.shop.bot.callbacks import AdminCB
from app.modules.shop.db.models import Category, DeliveryType, Order, Product
from app.modules.shop.utils.formatting import money


def _back(kb: InlineKeyboardBuilder, section: str, id: int = 0, action: str = "") -> None:
    kb.button(text="« Quay lại", callback_data=AdminCB(section=section, id=id, action=action))


def menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📊 Thống kê", callback_data=AdminCB(section="stats"))
    kb.button(text="📂 Danh mục & sản phẩm", callback_data=AdminCB(section="cats"))
    kb.button(text="🕐 Đơn chờ giao", callback_data=AdminCB(section="pending"))
    kb.button(text="💸 Nạp tiền chưa khớp", callback_data=AdminCB(section="unmatched"))
    kb.button(text="📣 Gửi thông báo", callback_data=AdminCB(section="bc"))
    kb.button(text="❓ Lệnh admin", callback_data=AdminCB(section="help"))
    kb.adjust(2, 2, 2)
    return kb.as_markup()


def back_to_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    _back(kb, "menu")
    return kb.as_markup()


def categories(items: list[Category]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for c in items:
        kb.button(text=f"{'🟢' if c.is_active else '⚪️'} {c.name}", callback_data=AdminCB(section="cat", id=c.id))
    kb.button(text="📦 Sản phẩm không danh mục", callback_data=AdminCB(section="uncat"))
    kb.button(text="➕ Thêm danh mục", callback_data=AdminCB(section="cat", action="add"))
    _back(kb, "menu")
    kb.adjust(1)
    return kb.as_markup()


def category(cat: Category, products: list[Product], stock: dict[int, int]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for p in products:
        left = {DeliveryType.MANUAL: "tay", DeliveryType.DIGITAL: "∞", DeliveryType.LICENSE: "∞"}.get(
            p.delivery_type, stock.get(p.id, 0)
        )
        kb.button(
            text=f"{'📌' if p.is_pinned else ''}{'🟢' if p.is_active else '⚪️'} {p.name} | {money(p.price)} | {left}",
            callback_data=AdminCB(section="prod", id=p.id),
        )
    kb.button(text="➕ Thêm sản phẩm", callback_data=AdminCB(section="cat", id=cat.id, action="addprod"))
    kb.button(text="✏️ Đổi tên", callback_data=AdminCB(section="cat", id=cat.id, action="rename"))
    kb.button(
        text="🙈 Ẩn" if cat.is_active else "👁 Hiện", callback_data=AdminCB(section="cat", id=cat.id, action="toggle")
    )
    kb.button(text="🗑 Xóa", callback_data=AdminCB(section="cat", id=cat.id, action="delete"))
    _back(kb, "cats")
    kb.adjust(*([1] * len(products)), 1, 3, 1)
    return kb.as_markup()


def uncategorized(products: list[Product], stock: dict[int, int]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for p in products:
        left = {DeliveryType.MANUAL: "tay", DeliveryType.DIGITAL: "∞", DeliveryType.LICENSE: "∞"}.get(
            p.delivery_type, stock.get(p.id, 0)
        )
        kb.button(
            text=f"{'📌' if p.is_pinned else ''}{'🟢' if p.is_active else '⚪️'} {p.name} | {money(p.price)} | {left}",
            callback_data=AdminCB(section="prod", id=p.id),
        )
    _back(kb, "cats")
    kb.adjust(1)
    return kb.as_markup()


def product(p: Product) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()

    def b(text: str, action: str) -> None:
        kb.button(text=text, callback_data=AdminCB(section="prod", id=p.id, action=action))

    if p.delivery_type == DeliveryType.STOCK:
        b("📥 Nhập hàng", "stock")
        b("🧹 Xóa hàng tồn", "clear")
    b("✏️ Tên", "edit_name")
    b("💵 Giá", "edit_price")
    b("📝 Mô tả", "edit_desc")
    b("🔢 Min", "edit_min")
    b("🔢 Max", "edit_max")
    b("🔁 Đổi kiểu giao", "type")
    b("🙈 Ẩn" if p.is_active else "👁 Hiện", "toggle")
    b("📍 Bỏ ghim" if p.is_pinned else "📌 Ghim lên đầu", "pin")
    b("🗑 Xóa", "delete")
    if p.category_id:
        _back(kb, "cat", p.category_id)
    else:
        _back(kb, "uncat")
    if p.delivery_type == DeliveryType.STOCK:
        kb.adjust(2, 3, 2, 2, 1, 1)
    else:
        kb.adjust(3, 2, 2, 1, 1)
    return kb.as_markup()


def confirm(section: str, id: int, action: str, back_section: str, back_id: int = 0) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Chắc chắn", callback_data=AdminCB(section=section, id=id, action=action))
    _back(kb, back_section, back_id)
    kb.adjust(2)
    return kb.as_markup()


def pending_orders(orders: list[Order]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for o in orders:
        kb.button(
            text=f"{o.code} | {o.product_name} ×{o.quantity} | {money(o.total)}",
            callback_data=AdminCB(section="order", id=o.id),
        )
    _back(kb, "menu")
    kb.adjust(1)
    return kb.as_markup()


def pending_order_actions(order_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📤 Giao hàng", callback_data=AdminCB(section="order", id=order_id, action="deliver"))
    kb.button(text="❌ Hủy & hoàn tiền", callback_data=AdminCB(section="order", id=order_id, action="cancel"))
    kb.adjust(2)
    return kb.as_markup()


def broadcast_confirm() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Gửi", callback_data=AdminCB(section="bc", action="send"))
    kb.button(text="✖️ Hủy", callback_data=AdminCB(section="bc", action="cancel"))
    kb.adjust(2)
    return kb.as_markup()


def cancel() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="✖️ Hủy", callback_data=AdminCB(section="menu", action="cancel"))
    return kb.as_markup()
