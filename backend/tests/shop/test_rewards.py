"""Điểm danh + giới thiệu bạn bè."""

from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.modules.shop.db.models import CheckIn, Transaction, TransactionType, User
from app.modules.shop.services import checkin, referral
from app.modules.shop.services.payment.base import PaymentEvent
from app.modules.shop.services.payment.processing import process_payment
from tests.shop.conftest import make_user
from tests.shop.test_web_admin import H, login

TZ = ZoneInfo("Asia/Ho_Chi_Minh")


async def _enable_checkin(session, **kw):
    cfg = {"enabled": True, "base": 1000, "step": 500, "max_streak": 3, "require_deposit": False} | kw
    return await checkin.update_config(session, **cfg)


def test_reward_formula():
    cfg = {"base": 1000, "step": 500, "max_streak": 3}
    assert [checkin.reward_for(cfg, s) for s in (1, 2, 3, 4, 10)] == [1000, 1500, 2000, 2000, 2000]


async def test_checkin_disabled_and_requires_deposit(session):
    user = await make_user(session)
    uid = user.id
    with pytest.raises(checkin.CheckInError):
        await checkin.check_in(session, uid, TZ)
    await _enable_checkin(session, require_deposit=True)
    with pytest.raises(checkin.CheckInError, match="nạp"):
        await checkin.check_in(session, uid, TZ)
    await process_payment(session, PaymentEvent("sepay", "t1", 10_000, f"NAP{uid}"), prefix="NAP")
    res = await checkin.check_in(session, uid, TZ)
    assert res.amount == 1000 and res.streak == 1 and res.balance == 11_000


async def test_checkin_once_per_day_and_streak(session):
    user = await make_user(session)
    uid = user.id
    await _enable_checkin(session)
    res = await checkin.check_in(session, uid, TZ)
    assert (res.amount, res.streak, res.next_reward) == (1000, 1, 1500)
    with pytest.raises(checkin.CheckInError, match="đã điểm danh"):
        await checkin.check_in(session, uid, TZ)
    st = await checkin.status(session, uid, TZ)
    assert st.checked_today and st.streak == 1

    # Giả lập: hôm qua đã điểm danh với chuỗi 2 -> hôm nay chuỗi 3
    row = (await session.execute(select(CheckIn).where(CheckIn.user_id == uid))).scalar_one()
    row.day = row.day - timedelta(days=1)
    row.streak = 2
    await session.commit()
    res = await checkin.check_in(session, uid, TZ)
    assert (res.amount, res.streak) == (2000, 3)

    # Bỏ 1 ngày -> chuỗi về 1
    for r in (await session.execute(select(CheckIn).where(CheckIn.user_id == uid))).scalars():
        r.day = r.day - timedelta(days=5)
    await session.commit()
    st = await checkin.status(session, uid, TZ)
    assert not st.checked_today and st.streak == 0 and st.next_reward == 1000
    txs = (await session.execute(select(Transaction).where(Transaction.type == TransactionType.CHECKIN))).scalars()
    assert sum(t.amount for t in txs) == 3000


async def test_referral_config_overrides_env(session):
    ref = await make_user(session, user_id=500001)
    await make_user(session, user_id=500002, referrer_id=ref.id)
    # .env mặc định 0% -> không có hoa hồng
    r = await process_payment(session, PaymentEvent("sepay", "a1", 100_000, "NAP500002"), prefix="NAP")
    assert r.referral_bonus == 0
    await referral.update_config(session, enabled=True, percent=10)  # mặc định: tính theo đơn mua
    r = await process_payment(session, PaymentEvent("sepay", "a1b", 100_000, "NAP500002"), prefix="NAP")
    assert r.referral_bonus == 0  # nạp tiền không còn tính hoa hồng
    await referral.update_config(session, enabled=True, percent=10, basis="topup")
    r = await process_payment(session, PaymentEvent("sepay", "a2", 100_000, "NAP500002"), prefix="NAP")
    assert r.referral_bonus == 10_000
    await referral.update_config(session, enabled=False, percent=10, basis="topup")
    r = await process_payment(
        session, PaymentEvent("sepay", "a3", 100_000, "NAP500002"), prefix="NAP", referral_percent=5
    )
    assert r.referral_bonus == 0  # web admin tắt thì .env không bật lại được
    assert await referral.stats(session, 500001) == (1, 10_000)
    top = await referral.top_referrers(session)
    assert top[0]["id"] == 500001 and top[0]["referrals"] == 1 and top[0]["earned"] == 10_000
    with pytest.raises(Exception):  # noqa: B017
        await referral.update_config(session, enabled=True, percent=80)


async def test_rewards_api(client, session):
    await login(client)
    resp = await client.put(
        "/api/admin/rewards/checkin",
        json={"enabled": True, "base": 500, "step": 100, "max_streak": 7, "require_deposit": False},
        headers=H,
    )
    assert (await resp.json())["enabled"] is True
    resp = await client.put("/api/admin/rewards/referral", json={"enabled": True, "percent": 5}, headers=H)
    assert (await resp.json())["percent"] == 5
    bad = await client.put("/api/admin/rewards/referral", json={"enabled": True, "percent": 90}, headers=H)
    assert bad.status == 400

    user = await make_user(session)
    await checkin.check_in(session, user.id, TZ)
    data = await (await client.get("/api/admin/rewards")).json()
    assert data["checkin"]["stats"]["today"] == 1 and data["referral"]["config"]["percent"] == 5
    assert (await session.get(User, user.id)).balance == 500
