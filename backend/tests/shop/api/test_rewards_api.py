"""Bản FastAPI (/api/shop) của các test web trong tests/shop/test_rewards.py."""

from zoneinfo import ZoneInfo

from app.modules.shop.db.models import User
from app.modules.shop.services import checkin
from tests.shop.api.helpers import H, login
from tests.shop.conftest import make_user

TZ = ZoneInfo("Asia/Ho_Chi_Minh")


async def _enable_checkin(session, **kw):
    cfg = {"enabled": True, "base": 1000, "step": 500, "max_streak": 3, "require_deposit": False} | kw
    return await checkin.update_config(session, **cfg)


async def test_rewards_api(client, session):
    await login(client)
    resp = await client.put(
        "/api/shop/rewards/checkin",
        json={"enabled": True, "base": 500, "step": 100, "max_streak": 7, "require_deposit": False},
        headers=H,
    )
    assert (await resp.json())["enabled"] is True
    resp = await client.put("/api/shop/rewards/referral", json={"enabled": True, "percent": 5}, headers=H)
    assert (await resp.json())["percent"] == 5
    bad = await client.put("/api/shop/rewards/referral", json={"enabled": True, "percent": 90}, headers=H)
    assert bad.status == 400

    user = await make_user(session)
    await checkin.check_in(session, user.id, TZ)
    data = await (await client.get("/api/shop/rewards")).json()
    assert data["checkin"]["stats"]["today"] == 1 and data["referral"]["config"]["percent"] == 5
    assert (await session.get(User, user.id)).balance == 500
