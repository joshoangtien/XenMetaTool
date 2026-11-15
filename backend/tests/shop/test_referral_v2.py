"""Giới thiệu: hoa hồng theo đơn mua, thời gian hưởng, mức tối thiểu, thu hồi, mã chào mừng."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.modules.shop.db.models import DeliveryType, Transaction, TransactionType, User
from app.modules.shop.services import coupon as coupon_service
from app.modules.shop.services import order as order_service
from app.modules.shop.services import referral
from app.modules.shop.services.errors import CouponInvalid
from app.modules.shop.services.payment.base import PaymentEvent
from app.modules.shop.services.payment.processing import process_payment
from tests.shop.conftest import make_product, make_user

REF, NEW = 700001, 700002


async def _setup(session, **cfg):
    await make_user(session, user_id=REF)
    await make_user(session, user_id=NEW, balance=500_000, referrer_id=REF)
    await referral.update_config(session, **({"enabled": True, "percent": 5} | cfg))


async def _bal(session, uid):
    return (await session.get(User, uid, populate_existing=True)).balance


async def test_commission_on_purchase_not_topup(session):
    await _setup(session)
    product = await make_product(session, price=100_000, stock=5)
    # Nạp tiền không có hoa hồng
    r = await process_payment(session, PaymentEvent("sepay", "t1", 200_000, f"NAP{NEW}"), prefix="NAP")
    assert r.referral_bonus == 0
    res = await order_service.purchase(session, NEW, product.id, 2)
    assert res.referral == (REF, 10_000)
    assert await _bal(session, REF) == 10_000
    # Gọi lại không trả 2 lần
    assert await referral.reward_order(session, res.order.id) is None
    assert await _bal(session, REF) == 10_000


async def test_window_and_min_amount(session):
    await _setup(session, window_days=90, min_amount=50_000)
    cheap = await make_product(session, price=20_000, stock=10)
    res = await order_service.purchase(session, NEW, cheap.id, 1)  # 20k < 50k tối thiểu
    assert res.referral is None
    res = await order_service.purchase(session, NEW, cheap.id, 3)  # 60k
    assert res.referral == (REF, 3_000)
    # Quá 90 ngày kể từ khi tham gia -> hết hưởng
    referee = await session.get(User, NEW)
    referee.created_at = datetime.now(UTC) - timedelta(days=91)
    await session.commit()
    res = await order_service.purchase(session, NEW, cheap.id, 3)
    assert res.referral is None


async def test_cancel_refund_claws_back(session):
    await _setup(session)
    product = await make_product(session, price=100_000, delivery_type=DeliveryType.MANUAL)
    res = await order_service.purchase(session, NEW, product.id, 1)
    assert await _bal(session, REF) == 5_000
    await order_service.cancel_order(session, res.order.id, "hết hàng")
    assert await _bal(session, REF) == 0
    txs = (await session.execute(select(Transaction).where(Transaction.type == TransactionType.REFERRAL))).scalars()
    assert sorted(t.amount for t in txs) == [-5_000, 5_000]
    assert await referral.stats(session, REF) == (1, 0)


async def test_qr_order_pays_commission_once(session):
    await _setup(session)
    product = await make_product(session, price=40_000, stock=2)
    order = (await order_service.create_awaiting_order(session, NEW, product.id, 1)).order
    r = await process_payment(session, PaymentEvent("sepay", "q1", 40_000, order.code), prefix="NAP")
    assert r.order_paid and (r.referrer_id, r.referral_bonus) == (REF, 2_000)
    assert await _bal(session, REF) == 2_000


async def test_banned_referrer_gets_nothing(session):
    await _setup(session)
    ref = await session.get(User, REF)
    ref.is_banned = True
    await session.commit()
    product = await make_product(session, price=10_000, stock=1)
    assert (await order_service.purchase(session, NEW, product.id, 1)).referral is None


async def test_welcome_coupon_personal_and_single_use(session):
    await _setup(session, welcome_percent=10, welcome_days=30)
    newbie = await session.get(User, NEW)
    coupon = await referral.create_welcome_coupon(session, newbie)
    await session.commit()
    assert coupon.percent == 10 and coupon.owner_user_id == NEW and coupon.max_uses == 1
    other = await make_user(session, user_id=700003, balance=100_000)
    with pytest.raises(CouponInvalid):
        await coupon_service.get_valid_coupon(session, coupon.code, other.id)  # người khác không dùng được
    found = await coupon_service.find_personal_coupon(session, NEW)
    assert found is not None and found.code == coupon.code

    product = await make_product(session, price=100_000, stock=3)
    res = await order_service.purchase(session, NEW, product.id, 1, coupon.code)
    assert res.order.total == 90_000 and res.referral == (REF, 4_500)  # hoa hồng tính trên số thực trả
    assert await coupon_service.find_personal_coupon(session, NEW) is None  # dùng 1 lần

    # Không bật mã chào mừng hoặc không có người giới thiệu -> không tạo
    plain = await make_user(session, user_id=700004)
    assert await referral.create_welcome_coupon(session, plain) is None


async def test_config_validation(session):
    with pytest.raises(Exception):  # noqa: B017
        await referral.update_config(session, enabled=True, percent=5, basis="xyz")
    with pytest.raises(Exception):  # noqa: B017
        await referral.update_config(session, enabled=True, percent=5, welcome_percent=90)
