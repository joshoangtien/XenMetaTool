"""Bán key XenMetaTool qua bot, liên kết tài khoản Telegram ↔ XenMeta, kích hoạt key từ bot."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import insert, select, update

from app.modules.auth.models import User as XUser
from app.modules.licenses import keys
from app.modules.licenses.models import LicenseKey
from app.modules.shop.db.models import DeliveryType, LinkToken, OrderStatus, User
from app.modules.shop.services import order as order_service
from app.modules.shop.services import warranty, xenmeta
from app.modules.shop.services.errors import ServiceError
from tests.shop.conftest import make_product, make_user
from tests.shop.test_bot_flow import harness  # noqa: F401 — fixture dùng chung

pytestmark = pytest.mark.usefixtures("xenmeta_tables")

LK = LicenseKey.__table__
XU = XUser.__table__


async def license_product(session, plan="pro", days=30, price=100_000, **kw):
    return await make_product(
        session, price=price, delivery_type=DeliveryType.LICENSE, license_plan=plan, license_days=days, **kw
    )


async def xuser(session, uid="u1", email="a@x.com", plan="free", expires=None):
    await session.execute(
        insert(XU).values(id=uid, email=email, name="A", password_hash="x", plan=plan, plan_expires_at=expires)
    )
    await session.commit()


async def key_rows(session, order_id):
    return (await session.execute(select(LK).where(LK.c.note == xenmeta.order_note(order_id)))).all()


async def test_wallet_purchase_issues_keys(session):
    product = await license_product(session, days=30)
    await make_user(session, user_id=5001, balance=500_000)
    result = await order_service.purchase(session, 5001, product.id, 2)
    assert result.order.status == OrderStatus.COMPLETED
    codes = [i.content for i in result.items]
    assert len(codes) == 2 and all(keys.normalize(c) for c in codes) and codes[0] != codes[1]
    rows = await key_rows(session, result.order.id)
    assert {(r.plan, r.duration_days, r.max_uses, r.uses) for r in rows} == {("pro", 30, 1, 0)}
    assert {r.key_hash for r in rows} == {keys.hash_key(keys.normalize(c)) for c in codes}
    # tải lại hàng / bảo hành dùng chung đường giao hàng kho
    assert await order_service.delivered_contents(session, result.order) == codes


async def test_transfer_order_gets_keys_only_when_paid(session):
    product = await license_product(session)
    await make_user(session, user_id=5002, balance=500_000)
    awaiting = (await order_service.create_awaiting_order(session, 5002, product.id, 1)).order
    assert await key_rows(session, awaiting.id) == []
    order = await order_service._lock_order(session, awaiting.id)
    settled = await order_service.settle_locked_order(session, order)
    await session.commit()
    assert settled.order.status == OrderStatus.COMPLETED and len(settled.items) == 1
    assert len(await key_rows(session, awaiting.id)) == 1


async def test_license_product_needs_valid_plan(session):
    product = await license_product(session, plan="free")
    await make_user(session, user_id=5003, balance=500_000)
    with pytest.raises(ServiceError):
        await order_service.purchase(session, 5003, product.id, 1)
    user = await session.get(User, 5003)
    await session.refresh(user)
    assert user.balance == 500_000  # rollback: không trừ tiền


async def test_cancel_revokes_unused_keys(session):
    product = await license_product(session)
    await make_user(session, user_id=5004, balance=500_000)
    await xuser(session)
    result = await order_service.purchase(session, 5004, product.id, 1)
    await order_service.cancel_order(session, result.order.id, "test")
    assert all(r.revoked_at is not None for r in await key_rows(session, result.order.id))
    with pytest.raises(ServiceError, match="thu hồi"):
        await xenmeta.redeem_for(session, "u1", result.items[0].content)


async def test_link_token_single_use_and_relink(session):
    await xuser(session)
    a = await make_user(session, user_id=5005)
    b = await make_user(session, user_id=5006)
    token, expires = await xenmeta.create_link_token(session, "u1")
    assert expires > datetime.now(UTC)
    account = await xenmeta.consume_link_token(session, a, token)
    assert account.email == "a@x.com" and a.xenmeta_user_id == "u1"
    with pytest.raises(ServiceError, match="hết hạn"):
        await xenmeta.consume_link_token(session, a, token)  # dùng 1 lần

    # 1 tài khoản XenMeta chỉ gắn 1 Telegram: liên kết mới chuyển sang khách b
    token2, _ = await xenmeta.create_link_token(session, "u1")
    await xenmeta.consume_link_token(session, b, token2)
    await session.refresh(a)
    assert a.xenmeta_user_id is None and (await xenmeta.linked_customer(session, "u1")).id == 5006

    token3, _ = await xenmeta.create_link_token(session, "u1")
    await session.execute(update(LinkToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    await session.commit()
    with pytest.raises(ServiceError):
        await xenmeta.consume_link_token(session, a, token3)

    assert await xenmeta.unlink(session, customer_id=5006)
    assert await xenmeta.linked_customer(session, "u1") is None


async def test_redeem_from_bot_upgrades_and_extends(session):
    product = await license_product(session, days=30)
    await make_user(session, user_id=5007, balance=1_000_000)
    await xuser(session)
    result = await order_service.purchase(session, 5007, product.id, 2)
    k1, k2 = (i.content for i in result.items)

    before = datetime.now(UTC)
    act = await xenmeta.redeem_for(session, "u1", k1)
    assert act.plan == "pro" and act.email == "a@x.com"
    assert timedelta(days=29) < act.expires_at - before < timedelta(days=31)
    with pytest.raises(ServiceError, match="đã dùng"):
        await xenmeta.redeem_for(session, "u1", k1)
    assert [done for _, _, done in await xenmeta.order_keys(session, result.order.id)] == [True, False]

    act2 = await xenmeta.redeem_for(session, "u1", k2)  # cùng gói: cộng dồn từ hạn hiện tại
    assert act2.expires_at - act.expires_at == timedelta(days=30)
    user = (await session.execute(select(XU).where(XU.c.id == "u1"))).first()
    assert user.plan == "pro"

    with pytest.raises(ServiceError, match="định dạng"):
        await xenmeta.redeem_for(session, "u1", "not-a-key")


async def test_redeem_refuses_downgrade(session):
    product = await license_product(session, plan="pro", days=None)
    await make_user(session, user_id=5008, balance=1_000_000)
    await xuser(session, plan="business")
    result = await order_service.purchase(session, 5008, product.id, 1)
    with pytest.raises(ServiceError, match="cao hơn"):
        await xenmeta.redeem_for(session, "u1", result.items[0].content)
    row = (await key_rows(session, result.order.id))[0]
    assert row.uses == 0  # bị từ chối thì không mất lượt


async def test_warranty_replace_issues_new_key(session):
    product = await license_product(session, warranty_unit="day", warranty_value=7)
    await make_user(session, user_id=5009, balance=1_000_000)
    order = (await order_service.purchase(session, 5009, product.id, 1)).order
    claim = await warranty.create_claim(session, order.id, 5009, "key lỗi")
    res = await warranty.resolve_replace(session, claim.id, 900, quantity=1)
    assert len(res.contents) == 1 and keys.normalize(res.contents[0])
    assert len(await key_rows(session, order.id)) == 2


async def test_bot_link_and_activate_flow(session, harness):  # noqa: F811
    from app.modules.shop.bot.callbacks import LicenseCB
    from tests.shop.test_bot_flow import USER, cb, msg

    await xuser(session, email="khach@x.com")
    product = await license_product(session, days=None)
    await harness(msg(USER, "/start"))  # tạo khách
    user = await session.get(User, USER)
    user.balance = 500_000
    await session.commit()
    order = (await order_service.purchase(session, USER, product.id, 1)).order

    out = await harness(cb(USER, LicenseCB(action="act", id=order.id).pack()))
    assert any("chưa liên kết" in t for t in out)

    out = await harness(msg(USER, "/start link_sai-ma"))
    assert any("hết hạn" in t for t in out)
    token, _ = await xenmeta.create_link_token(session, "u1")
    out = await harness(msg(USER, f"/start {xenmeta.LINK_PREFIX}{token}"))
    assert any("khach@x.com" in t for t in out)

    out = await harness(cb(USER, LicenseCB(action="act", id=order.id).pack()))
    assert any("Đã kích hoạt" in t and "Pro" in t and "không hết hạn" in t for t in out)
    out = await harness(cb(USER, LicenseCB(action="act", id=order.id).pack()))
    assert any("đều đã được kích hoạt" in t for t in out) or not out

    out = await harness(msg(USER, "👤 Tài khoản"))
    assert any("khach@x.com" in t for t in out)
    await harness(cb(USER, LicenseCB(action="unlink").pack()))
    assert await xenmeta.linked_customer(session, "u1") is None
