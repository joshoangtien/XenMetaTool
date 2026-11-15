from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, TelegramObject

from app.modules.shop.bot import texts


class EscapeStateMiddleware(BaseMiddleware):
    """Đang ở bước nhập liệu (FSM) mà bấm nút menu hoặc gõ lệnh /... thì thoát bước đó.

    Nếu không, lệnh/nút sẽ bị handler của state "nuốt" như dữ liệu nhập (vd thành 1 dòng hàng trong kho).
    Phải đăng ký ở `dp.message.outer_middleware` (chạy sau FSMContextMiddleware).
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, Message) and data.get("raw_state") is not None:
            text = event.text or ""
            if text.startswith("/") or text in texts.MENU_BUTTONS:
                state: FSMContext = data["state"]
                await state.clear()
                data["raw_state"] = None
        return await handler(event, data)
