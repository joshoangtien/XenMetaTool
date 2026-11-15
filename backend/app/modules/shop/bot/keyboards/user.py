from aiogram.types import InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.modules.shop.bot import texts
from app.modules.shop.bot.callbacks import (
    BinanceCB,
    BuyCB,
    CategoryCB,
    NavCB,
    OrderCB,
    OrderPayCB,
    OrdersPageCB,
    ProductCB,
    QtyCB,
    QtyStepCB,
    TopUpCB,
    WarrantyCB,
)
from app.modules.shop.db.models import Category, DeliveryType, Order, Product
from app.modules.shop.services.shop_layout import split_icon
from app.modules.shop.utils.formatting import money

QTY_PRESETS = (1, 5, 10, 50)
TOPUP_PRESETS = (20_000, 50_000, 100_000, 200_000, 500_000, 1_000_000)


def main_menu(is_admin: bool = False) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text=texts.BTN_SHOP), KeyboardButton(text=texts.BTN_TOPUP)],
        [KeyboardButton(text=texts.BTN_ACCOUNT), KeyboardButton(text=texts.BTN_ORDERS)],
        [KeyboardButton(text=texts.BTN_CHECKIN), KeyboardButton(text=texts.BTN_REFER)],
        [KeyboardButton(text=texts.BTN_GAME), KeyboardButton(text=texts.BTN_SUPPORT)],
    ]
    if is_admin:
        rows[-1].append(KeyboardButton(text=texts.BTN_ADMIN))
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, is_persistent=True)


def _icon_button(kb: InlineKeyboardBuilder, text: str, callback_data, icon: str | None, style: str | None) -> None:
    """Nút có icon: emoji thường ghép vào chữ; ID custom emoji (logo) gắn bằng icon_custom_emoji_id."""
    prefix, custom_id = split_icon(icon)
    extra = {}
    if custom_id:
        extra["icon_custom_emoji_id"] = custom_id
    if style:
        extra["style"] = style
    kb.button(text=f"{prefix}{text}", callback_data=callback_data, **extra)


def _product_button(
    kb: InlineKeyboardBuilder, p: Product, stock: dict[int, int], sale: int, pin: bool, show_stock: bool = True
) -> None:
    left = "∞" if p.delivery_type != DeliveryType.STOCK else stock.get(p.id, 0)
    price = p.price - p.price * sale // 100
    tag = ("📌" if pin and p.is_pinned and not p.icon else "") + ("🔥" if sale else "")
    text = f"{tag}{p.name} | {money(price)}" + (f" | 📦 {left}" if show_stock else "")
    _icon_button(kb, text, ProductCB(id=p.id), p.icon, p.button_style)


def _category_button(kb: InlineKeyboardBuilder, cat: Category) -> None:
    _icon_button(kb, cat.name, CategoryCB(id=cat.id), cat.icon or "📂", cat.button_style)


def _grid(count: int, columns: int) -> list[int]:
    """Kích thước từng hàng cho `count` nút xếp `columns` cột (hàng cuối có thể ít hơn)."""
    rows = [columns] * (count // columns)
    if count % columns:
        rows.append(count % columns)
    return rows


def shop_home(
    pinned: list[Product],
    categories: list[Category],
    loose: list[Product],
    stock: dict[int, int],
    sale_for: dict[int, int],
    layout: dict | None = None,
) -> InlineKeyboardMarkup:
    """Màn hình Mua hàng: lưới danh mục (N cột) + danh sách sản phẩm ghim / không danh mục (full width)."""
    layout = layout or {"category_columns": 3, "order": "categories_first", "show_stock": True}
    columns = int(layout.get("category_columns", 3))
    show_stock = bool(layout.get("show_stock", True))
    kb = InlineKeyboardBuilder()
    sizes: list[int] = []

    def add_categories() -> None:
        for cat in categories:
            _category_button(kb, cat)
        sizes.extend(_grid(len(categories), columns))

    def add_products() -> None:
        for p in pinned:
            _product_button(kb, p, stock, sale_for.get(p.id, 0), pin=True, show_stock=show_stock)
        for p in loose:
            _product_button(kb, p, stock, sale_for.get(p.id, 0), pin=False, show_stock=show_stock)
        sizes.extend([1] * (len(pinned) + len(loose)))

    if layout.get("order") == "products_first":
        add_products()
        add_categories()
    else:
        add_categories()
        add_products()
    if sizes:
        kb.adjust(*sizes)
    return kb.as_markup()


def products(
    items: list[Product], stock: dict[int, int], sale_percent: int = 0, show_stock: bool = True
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for p in items:
        _product_button(kb, p, stock, sale_percent, pin=True, show_stock=show_stock)
    kb.button(text=texts.BTN_BACK, callback_data=NavCB(to="shop"))
    kb.adjust(1)
    return kb.as_markup()


def strip_icons(markup: InlineKeyboardMarkup | None) -> InlineKeyboardMarkup | None:
    """Bản sao bàn phím không có icon custom emoji (dùng khi Telegram từ chối, vd chủ bot không có Premium)."""
    if markup is None:
        return None
    rows = [[b.model_copy(update={"icon_custom_emoji_id": None}) for b in row] for row in markup.inline_keyboard]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def qty_bounds(product: Product, available: int | None) -> tuple[int, int]:
    """(min, max) số lượng mua được; DIGITAL luôn là 1."""
    if product.delivery_type == DeliveryType.DIGITAL:
        return 1, 1
    upper = product.max_qty if available is None else min(product.max_qty, available)
    return product.min_qty, upper


def product_qty(product: Product, available: int | None) -> InlineKeyboardMarkup:
    """Trang sản phẩm: chỉ 1 nút Mua ngay (số lượng chỉnh ở màn hình thanh toán nếu sản phẩm cho phép)."""
    kb = InlineKeyboardBuilder()
    low, high = qty_bounds(product, available)
    if high >= low:
        kb.button(text=texts.BTN_BUY_NOW, callback_data=QtyCB(product_id=product.id, qty=low))
    back = CategoryCB(id=product.category_id) if product.category_id else NavCB(to="shop")
    kb.button(text=texts.BTN_BACK, callback_data=back)
    kb.adjust(1)
    return kb.as_markup()


def confirm_order(
    can_afford: bool,
    has_coupon: bool,
    qr_enabled: bool = False,
    balance: int | None = None,
    qty: tuple[int, int, int] | None = None,
    binance_enabled: bool = False,
) -> InlineKeyboardMarkup:
    """Luôn hiện 2 cách: Thanh toán QR (chuyển khoản, giữ hàng 15') và Thanh toán bằng số dư.
    qty=(hiện tại, min, max): chỉ hiện bộ ➖ n ➕ khi sản phẩm cho mua nhiều hơn 1 mức."""
    kb = InlineKeyboardBuilder()
    sizes: list[int] = []
    if qty is not None and qty[2] > qty[1]:
        current, low, high = qty
        kb.button(text="➖" if current > low else "·", callback_data=QtyStepCB(d=-1))
        kb.button(text=texts.BTN_QTY.format(qty=current), callback_data=BuyCB(action="qty"))
        kb.button(text="➕" if current < high else "·", callback_data=QtyStepCB(d=1))
        sizes.append(3)
    if qr_enabled:
        kb.button(text=texts.BTN_PAY_QR, callback_data=BuyCB(action="qr"))
    if binance_enabled:
        kb.button(text=texts.BTN_PAY_BINANCE, callback_data=BuyCB(action="bnb"))
    wallet_text = (
        texts.BTN_PAY_WALLET_BAL.format(balance=money(balance)) if balance is not None else texts.BTN_PAY_WALLET
    )
    kb.button(text=wallet_text, callback_data=BuyCB(action="confirm"))
    if not can_afford and not qr_enabled and not binance_enabled:
        kb.button(text=texts.BTN_TOPUP_INLINE, callback_data=TopUpCB(amount=0))
    if not has_coupon:
        kb.button(text=texts.BTN_COUPON, callback_data=BuyCB(action="coupon"))
    kb.button(text=texts.BTN_CANCEL, callback_data=BuyCB(action="cancel"))
    kb.adjust(*sizes, 1)
    return kb.as_markup()


def orders_list(orders: list[Order], page: int, pages: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for o in orders:
        icon = texts.ORDER_STATUS.get(o.status.value, "")[:1]
        kb.button(text=f"{icon} {o.code} | {o.product_name} ×{o.quantity}", callback_data=OrderCB(id=o.id))
    kb.adjust(1)
    nav = []
    if page > 1:
        nav.append(("«", OrdersPageCB(page=page - 1)))
    if page < pages:
        nav.append(("»", OrdersPageCB(page=page + 1)))
    for text, cb in nav:
        kb.button(text=text, callback_data=cb)
    if nav:
        kb.adjust(*([1] * len(orders)), len(nav))
    return kb.as_markup()


def awaiting_order(order_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=texts.BTN_PAY_WALLET, callback_data=OrderPayCB(id=order_id, action="wallet"))
    kb.button(text=texts.BTN_CANCEL_ORDER, callback_data=OrderPayCB(id=order_id, action="cancel"))
    kb.adjust(1)
    return kb.as_markup()


def order_detail(order: Order, can_download: bool, back_page: int = 1, can_claim: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if can_claim:
        kb.button(text=texts.BTN_WARRANTY, callback_data=WarrantyCB(order_id=order.id))
    if order.status.value == "awaiting_payment":
        kb.button(text=texts.BTN_SHOW_QR, callback_data=OrderPayCB(id=order.id, action="qr"))
        kb.button(text=texts.BTN_PAY_WALLET, callback_data=OrderPayCB(id=order.id, action="wallet"))
        kb.button(text=texts.BTN_CANCEL_ORDER, callback_data=OrderPayCB(id=order.id, action="cancel"))
    if can_download:
        kb.button(text=texts.BTN_DOWNLOAD, callback_data=OrderCB(id=order.id, action="download"))
    kb.button(text=texts.BTN_BACK, callback_data=OrdersPageCB(page=back_page))
    kb.adjust(1)
    return kb.as_markup()


def topup_amounts(binance: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for amount in TOPUP_PRESETS:
        kb.button(text=money(amount), callback_data=TopUpCB(amount=amount))
    kb.button(text=texts.TOPUP_OTHER, callback_data=TopUpCB(amount=0))
    if binance:
        kb.button(text=texts.BTN_TOPUP_BINANCE, callback_data=BinanceCB(action="menu"))
    kb.adjust(3, 3, 1, 1)
    return kb.as_markup()


BINANCE_PRESETS = (5, 10, 20, 50, 100, 200)  # USDT


def binance_amounts() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for usdt in BINANCE_PRESETS:
        kb.button(text=f"{usdt} USDT", callback_data=BinanceCB(action="amt", v=usdt * 100))
    kb.button(text=texts.TOPUP_OTHER, callback_data=BinanceCB(action="amt", v=0))
    kb.adjust(3, 3, 1)
    return kb.as_markup()


def binance_topup_invoice(invoice_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=texts.BTN_BINANCE_CHECK, callback_data=BinanceCB(action="check", v=invoice_id))
    kb.button(text=texts.BTN_CANCEL, callback_data=BinanceCB(action="cancel", v=invoice_id))
    kb.adjust(1)
    return kb.as_markup()


def binance_order_invoice(invoice_id: int, order_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=texts.BTN_BINANCE_CHECK, callback_data=BinanceCB(action="check", v=invoice_id))
    kb.button(text=texts.BTN_PAY_WALLET, callback_data=OrderPayCB(id=order_id, action="wallet"))
    kb.button(text=texts.BTN_CANCEL_ORDER, callback_data=OrderPayCB(id=order_id, action="cancel"))
    kb.adjust(1)
    return kb.as_markup()


def cancel_inline() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=texts.BTN_CANCEL, callback_data=NavCB(to="close"))
    return kb.as_markup()
