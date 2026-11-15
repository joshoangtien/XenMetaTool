"""Giao diện menu Mua hàng trên bot: số cột danh mục, thứ tự hiển thị, icon/màu nút."""

import re

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.services.errors import ServiceError
from app.modules.shop.services.settings_store import get_setting, set_setting

KEY = "shop_layout"
DEFAULT = {"category_columns": 3, "order": "categories_first", "show_stock": True}
ORDERS = ("categories_first", "products_first")
BUTTON_STYLES = ("primary", "success", "danger")
_CUSTOM_EMOJI_ID = re.compile(r"^\d{5,32}$")


async def get_layout(session: AsyncSession) -> dict:
    return await get_setting(session, KEY, DEFAULT)


async def update_layout(session: AsyncSession, *, category_columns: int, order: str, show_stock: bool) -> dict:
    if not 1 <= category_columns <= 4:
        raise ServiceError("Số cột danh mục phải từ 1 đến 4")
    if order not in ORDERS:
        raise ServiceError("Thứ tự hiển thị không hợp lệ")
    cfg = {"category_columns": category_columns, "order": order, "show_stock": show_stock}
    await set_setting(session, KEY, cfg)
    await session.commit()
    return cfg


def clean_icon(value: str | None) -> str | None:
    """Chuẩn hóa ô icon: rỗng -> None; ID custom emoji (chuỗi số) hoặc tối đa vài ký tự emoji."""
    value = (value or "").strip()
    if not value:
        return None
    if _CUSTOM_EMOJI_ID.match(value):
        return value
    if len(value) > 16:
        raise ServiceError("Icon là 1 emoji (vd 🎬) hoặc ID custom emoji (chuỗi số)")
    return value


def clean_style(value: str | None) -> str | None:
    value = (value or "").strip() or None
    if value is not None and value not in BUTTON_STYLES:
        raise ServiceError("Màu nút phải là primary, success hoặc danger")
    return value


def split_icon(icon: str | None) -> tuple[str, str | None]:
    """(tiền tố chữ, custom_emoji_id). Emoji thường thì ghép vào chữ; ID số thì dùng icon_custom_emoji_id."""
    if not icon:
        return "", None
    if _CUSTOM_EMOJI_ID.match(icon):
        return "", icon
    return f"{icon} ", None
