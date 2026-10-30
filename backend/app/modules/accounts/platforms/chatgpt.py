"""ChatGPT: what can be known without signing in or using a private endpoint.

An access token says when it expires and sometimes the plan, read locally. An API key can be tried on the public
API. Neither says whether a ChatGPT account has been banned — that takes a person opening it.
"""

import base64
import binascii
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from app.modules.accounts.platforms.base import CHECK, AccountView, ActionResult, PlatformError, PlatformPlugin

MODELS_URL = "https://api.openai.com/v1/models"
AUTH_CLAIM = "https://api.openai.com/auth"
PAID_PLANS = {"plus", "pro", "team", "business", "enterprise", "edu"}


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=15)


def token_claims(token: str) -> dict[str, Any]:
    """The payload of a JWT, unverified: this reads our own token, it doesn't authenticate anyone."""
    try:
        payload = token.split(".")[1]
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError, binascii.Error):
        raise PlatformError("Access token không đúng định dạng", "input") from None
    if not isinstance(data, dict):
        raise PlatformError("Access token không đúng định dạng", "input")
    return data


def _check_token(token: str, result: ActionResult) -> None:
    claims = token_claims(token)
    exp = claims.get("exp")
    if isinstance(exp, int | float):
        result.expires_at = datetime.fromtimestamp(exp, UTC)
        if result.expires_at <= datetime.now(UTC):
            result.validity = "expired"
    auth = claims.get(AUTH_CLAIM)
    plan = auth.get("chatgpt_plan_type") if isinstance(auth, dict) else None
    if plan == "free":
        result.plan = "free"
    elif plan in PAID_PLANS:
        result.plan = "premium"


async def _check_api_key(key: str) -> bool:
    """True if the key works, False if it's refused. Other outcomes say nothing about the key."""
    try:
        async with _client() as client:
            r = await client.get(MODELS_URL, headers={"Authorization": f"Bearer {key}"})
    except httpx.TransportError:
        raise PlatformError("Không kết nối được OpenAI", "network", transient=True) from None
    if r.status_code == 200:
        return True
    if r.status_code == 401:
        return False
    if r.status_code == 429:
        raise PlatformError("OpenAI đang giới hạn yêu cầu", "rate_limit", transient=True)
    if r.status_code >= 500:
        raise PlatformError(f"OpenAI lỗi {r.status_code}", "platform", transient=True)
    raise PlatformError(f"OpenAI trả về {r.status_code}", "auth")


@dataclass(frozen=True)
class ChatGPTPlugin(PlatformPlugin):
    async def run_action(self, action_id: str, account: AccountView) -> ActionResult:
        token, key = account.credentials.get("access_token"), account.credentials.get("api_key")
        if not token and not key:
            raise PlatformError("Cần access token hoặc API key để kiểm tra, mật khẩu thì không được", "input")

        result = ActionResult()
        if token:
            _check_token(token, result)
        if key:
            if await _check_api_key(key):
                result.validity = "valid"
                result.message = "API key dùng được"
            else:
                result.validity = "invalid"
                result.message = "API key bị từ chối"
                return result
        if not result.message:
            # an unexpired token says nothing about a ban, so the status stays what it was
            result.message = "Token đã hết hạn" if result.validity == "expired" else "Token còn hạn"
        return result


PLUGIN = ChatGPTPlugin(
    key="chatgpt",
    label="ChatGPT",
    color="#10b981",
    url="https://chatgpt.com",
    billing_url="https://chatgpt.com/#pricing",
    credentials=(
        "password",
        "totp_secret",
        "recovery_email",
        "access_token",
        "refresh_token",
        "session_token",
        "api_key",
        "cookie",
    ),
    actions=(CHECK,),
)
