from app.modules.shop.config import Settings
from app.modules.shop.services.payment.base import (
    PaymentEvent,
    PaymentProvider,
    WebhookAuthError,
    WebhookError,
    WebhookPayloadError,
)
from app.modules.shop.services.payment.sepay import SePayProvider


def build_providers(settings: Settings) -> dict[str, PaymentProvider]:
    """Đăng ký các cổng thanh toán đã được cấu hình."""
    providers: dict[str, PaymentProvider] = {}
    if settings.sepay_api_key:
        sepay = SePayProvider(settings.sepay_api_key.get_secret_value())
        providers[sepay.name] = sepay
    return providers


__all__ = [
    "PaymentEvent",
    "PaymentProvider",
    "SePayProvider",
    "WebhookAuthError",
    "WebhookError",
    "WebhookPayloadError",
    "build_providers",
]
