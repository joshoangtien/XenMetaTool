from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from app.modules.shop.bot.callbacks import AdminCB
from app.modules.shop.bot.filters import IsAdmin
from app.modules.shop.bot.handlers.admin import broadcast, catalog, orders, panel, users


def get_router(admin_ids: list[int]) -> Router:
    router = Router(name="admin")
    router.message.filter(IsAdmin(admin_ids))
    router.callback_query.filter(IsAdmin(admin_ids))

    @router.callback_query(AdminCB.filter((F.section == "menu") & (F.action == "cancel")))
    async def cancel_input(callback: CallbackQuery, state: FSMContext) -> None:
        await state.clear()
        await callback.message.edit_text("Đã hủy.")
        await callback.answer()

    router.include_routers(panel.router, catalog.router, orders.router, users.router, broadcast.router)
    return router
