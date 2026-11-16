from aiogram import Router

from app.modules.shop.bot.handlers.user import (
    account,
    binance_pay,
    game,
    orders,
    qr_pay,
    rewards,
    shop,
    start,
    topup,
    warranty,
    xenmeta_link,
)


def get_router() -> Router:
    router = Router(name="user")
    router.include_routers(
        start.router,
        shop.router,
        qr_pay.router,
        binance_pay.router,
        orders.router,
        account.router,
        topup.router,
        game.router,
        warranty.router,
        rewards.router,
        xenmeta_link.router,
    )
    return router
