"""Interface chung cho các cổng nạp tiền (ngân hàng qua SePay/Casso, crypto...)."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


class WebhookError(Exception):
    status: int = 400


class WebhookAuthError(WebhookError):
    status = 401


class WebhookPayloadError(WebhookError):
    status = 400


@dataclass(frozen=True)
class PaymentEvent:
    """Một giao dịch tiền VÀO đã được cổng thanh toán xác nhận."""

    provider: str
    txn_id: str
    amount: int
    content: str
    raw: dict[str, Any] = field(default_factory=dict)


class PaymentProvider(ABC):
    #: Tên dùng trong URL webhook: /webhook/payment/{name}
    name: str

    @abstractmethod
    def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> list[PaymentEvent]:
        """Xác thực + parse request webhook.

        Trả về danh sách giao dịch tiền vào (có thể rỗng nếu là giao dịch tiền ra).
        Raise WebhookAuthError / WebhookPayloadError nếu request không hợp lệ.
        """

    def success_response(self) -> dict[str, Any]:
        return {"success": True}
