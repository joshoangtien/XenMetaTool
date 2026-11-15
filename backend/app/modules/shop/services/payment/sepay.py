"""SePay — https://docs.sepay.vn/tich-hop-webhooks.html

Cấu hình trên SePay: Webhook URL = https://<domain>/webhook/payment/sepay,
kiểu chứng thực "API Key" -> SePay gửi header `Authorization: Apikey <key>`.
"""

import hmac
import json
from collections.abc import Mapping

from app.modules.shop.services.payment.base import PaymentEvent, PaymentProvider, WebhookAuthError, WebhookPayloadError


class SePayProvider(PaymentProvider):
    name = "sepay"

    def __init__(self, api_key: str) -> None:
        if not api_key:
            raise ValueError("SePay API key không được để trống")
        self._api_key = api_key

    def _check_auth(self, headers: Mapping[str, str]) -> None:
        auth = headers.get("Authorization") or headers.get("authorization") or ""
        scheme, _, token = auth.partition(" ")
        if scheme.lower() != "apikey" or not hmac.compare_digest(token.strip(), self._api_key):
            raise WebhookAuthError("Sai API key")

    def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> list[PaymentEvent]:
        self._check_auth(headers)
        try:
            data = json.loads(body)
            txn_id = str(data["id"])
            transfer_type = data.get("transferType", "in")
            amount = int(data["transferAmount"])
        except (ValueError, KeyError, TypeError) as exc:
            raise WebhookPayloadError(f"Payload không hợp lệ: {exc}") from exc

        if transfer_type != "in" or amount <= 0:
            return []
        content = " ".join(str(data.get(k) or "") for k in ("content", "description", "code")).strip()
        return [PaymentEvent(provider=self.name, txn_id=txn_id, amount=amount, content=content, raw=data)]
