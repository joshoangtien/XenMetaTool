"""Shop: bot bán hàng Telegram (gộp từ repo telegram-bot).

Code bot nằm nguyên cấu trúc dưới `app/modules/shop/` (import `app.X` của repo cũ -> `app.modules.shop.X`).
Bảng dùng chung database với XenMetaTool, tên có tiền tố `shop_` và metadata riêng (`shop.db.base.Base`),
vẫn đi chung một chuỗi migration Alembic.
"""

from app.core.module import Module
from app.modules.shop.db import models  # noqa: F401 — đăng ký bảng cho Alembic

module = Module(name="shop")
