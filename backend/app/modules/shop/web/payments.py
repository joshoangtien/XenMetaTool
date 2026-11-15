from aiohttp import web
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.shop.bot.order_flow import notify_payment_result
from app.modules.shop.config import Settings
from app.modules.shop.services.notification import Notifier
from app.modules.shop.services.payment import PaymentProvider, WebhookError
from app.modules.shop.services.payment.processing import process_payment

PROVIDERS_KEY = web.AppKey("providers", dict[str, PaymentProvider])
SESSIONMAKER_KEY = web.AppKey("sessionmaker", async_sessionmaker[AsyncSession])
NOTIFIER_KEY = web.AppKey("notifier", Notifier)
SETTINGS_KEY = web.AppKey("settings", Settings)

MAX_BODY = 64 * 1024


async def payment_webhook(request: web.Request) -> web.Response:
    name = request.match_info["provider"]
    provider = request.app[PROVIDERS_KEY].get(name)
    if provider is None:
        raise web.HTTPNotFound()

    body = await request.content.read(MAX_BODY + 1)
    if len(body) > MAX_BODY:
        raise web.HTTPRequestEntityTooLarge(max_size=MAX_BODY, actual_size=len(body))

    try:
        events = provider.parse_webhook(request.headers, body)
    except WebhookError as exc:
        logger.warning("Webhook {} bị từ chối từ {}: {}", name, request.remote, exc)
        return web.json_response({"success": False, "message": str(exc)}, status=exc.status)

    settings = request.app[SETTINGS_KEY]
    notifier = request.app[NOTIFIER_KEY]
    for event in events:
        async with request.app[SESSIONMAKER_KEY]() as session:
            result = await process_payment(
                session, event, prefix=settings.topup_prefix, referral_percent=settings.referral_percent
            )
        logger.info(
            "Payment {}:{} {}đ -> {} (user={})",
            event.provider,
            event.txn_id,
            event.amount,
            result.status.value,
            result.user_id,
        )
        await notify_payment_result(notifier, settings, result)

    return web.json_response(provider.success_response())
