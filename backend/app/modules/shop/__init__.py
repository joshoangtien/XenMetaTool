"""Shop: bot bán hàng Telegram (gộp từ repo telegram-bot).

Code bot nằm nguyên cấu trúc dưới `app/modules/shop/` (import `app.X` của repo cũ -> `app.modules.shop.X`).
Bảng dùng chung database với XenMetaTool, tên có tiền tố `shop_` và metadata riêng (`shop.db.base.Base`),
vẫn đi chung một chuỗi migration Alembic.

Trong backend: API quản trị /api/shop/* (quyền shop.*), webhook thanh toán /api/shop/webhook/payment/{provider},
blog public /blog + /media. Polling Telegram và các vòng nền (hết hạn đơn, Binance Pay) chạy ở container `bot`
(`python -m app.modules.shop`).
"""

from fastapi import APIRouter

from app.core.module import Module
from app.modules.shop import runtime
from app.modules.shop.api import account, admin, binance, posts, public
from app.modules.shop.api.common import PERMISSIONS
from app.modules.shop.db import models  # noqa: F401 — đăng ký bảng cho Alembic

router = APIRouter()
for sub in [*admin.ROUTERS, posts.posts, binance.binance, account.account]:
    router.include_router(sub)

module = Module(
    name="shop",
    router=router,
    public_router=public.webhooks,
    root_router=public.pages,
    permissions=PERMISSIONS,
    on_startup=runtime.startup,
    on_shutdown=runtime.shutdown,
)
