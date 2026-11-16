from aiogram.filters.callback_data import CallbackData


class NavCB(CallbackData, prefix="nav"):
    to: str  # "shop" | "close"


class CategoryCB(CallbackData, prefix="cat"):
    id: int


class ProductCB(CallbackData, prefix="prd"):
    id: int


class QtyCB(CallbackData, prefix="qty"):
    product_id: int
    qty: int  # 0 = nhập tay


class BuyCB(CallbackData, prefix="buy"):
    action: str  # "confirm" | "coupon" | "cancel"


class OrdersPageCB(CallbackData, prefix="ords"):
    page: int


class OrderCB(CallbackData, prefix="ord"):
    id: int
    action: str = "view"  # "view" | "download"


class TopUpCB(CallbackData, prefix="top"):
    amount: int  # 0 = nhập tay


class AdminCB(CallbackData, prefix="adm"):
    section: str
    id: int = 0
    action: str = ""


class GameCB(CallbackData, prefix="game"):
    action: str  # "spin"


class OrderPayCB(CallbackData, prefix="opay"):
    id: int
    action: str  # "wallet" | "cancel" | "qr"


class WarrantyCB(CallbackData, prefix="wrt"):
    order_id: int


class QtyStepCB(CallbackData, prefix="qs"):
    d: int  # -1 | +1 trên màn hình thanh toán


class BinanceCB(CallbackData, prefix="bnb"):
    """Binance Pay: action "amt" (v = cents, 0 = nhập tay) | "check" / "cancel" (v = id hóa đơn) | "menu"."""

    action: str
    v: int = 0


class LicenseCB(CallbackData, prefix="lic"):
    """Key XenMetaTool: action "act" (id = đơn) kích hoạt 1 key cho tài khoản đã liên kết | "unlink"."""

    action: str
    id: int = 0
