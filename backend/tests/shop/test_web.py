import json

from aiohttp.test_utils import TestClient, TestServer

from app.modules.shop.config import Settings
from app.modules.shop.services.payment import SePayProvider
from app.modules.shop.web.server import create_app
from tests.shop.conftest import make_user


class FakeNotifier:
    def __init__(self) -> None:
        self.user_msgs: list[tuple[int, str]] = []
        self.admin_msgs: list[str] = []

    async def to_user(self, user_id, text, reply_markup=None):
        self.user_msgs.append((user_id, text))
        return True

    async def to_admins(self, text, reply_markup=None):
        self.admin_msgs.append(text)


def _settings() -> Settings:
    return Settings(_env_file=None, bot_token="1:x", stock_encryption_key="k", topup_prefix="NAP")


async def test_payment_webhook_end_to_end(sessionmaker, session):
    await make_user(session, user_id=100001)
    notifier = FakeNotifier()
    app = create_app(_settings(), sessionmaker, notifier, {"sepay": SePayProvider("key")})
    body = json.dumps({"id": 1, "content": "NAP100001", "transferType": "in", "transferAmount": 20000})
    async with TestClient(TestServer(app)) as client:
        resp = await client.post("/webhook/payment/sepay", data=body, headers={"Authorization": "Apikey key"})
        assert resp.status == 200 and (await resp.json()) == {"success": True}
        # Gửi lại: không cộng lần 2
        resp = await client.post("/webhook/payment/sepay", data=body, headers={"Authorization": "Apikey key"})
        assert resp.status == 200

        assert (await client.post("/webhook/payment/sepay", data=body)).status == 401
        assert (await client.post("/webhook/payment/unknown", data=body)).status == 404
        assert (await client.get("/health")).status == 200

    assert len(notifier.user_msgs) == 1 and notifier.user_msgs[0][0] == 100001
