import json

import pytest
from sqlalchemy import select

from app.modules.shop.db.models import Payment, PaymentStatus, User
from app.modules.shop.services.payment import SePayProvider, WebhookAuthError, WebhookPayloadError
from app.modules.shop.services.payment.base import PaymentEvent
from app.modules.shop.services.payment.processing import ProcessStatus, assign_payment, extract_user_id, process_payment
from app.modules.shop.services.payment.vietqr import vietqr_image_url
from tests.shop.conftest import make_user

API_KEY = "secret-key"


def sepay_body(**overrides) -> bytes:
    data = {
        "id": 92704,
        "gateway": "MBBank",
        "transactionDate": "2026-11-01 10:00:00",
        "accountNumber": "0123456789",
        "code": None,
        "content": "NAP100001 chuyen tien",
        "transferType": "in",
        "transferAmount": 50000,
        "accumulated": 1000000,
        "referenceCode": "FT123",
        "description": "",
    }
    data.update(overrides)
    return json.dumps(data).encode()


def test_sepay_parse_ok():
    events = SePayProvider(API_KEY).parse_webhook({"Authorization": f"Apikey {API_KEY}"}, sepay_body())
    assert events == [
        PaymentEvent(provider="sepay", txn_id="92704", amount=50000, content="NAP100001 chuyen tien", raw=events[0].raw)
    ]


def test_sepay_rejects_bad_auth_and_payload():
    provider = SePayProvider(API_KEY)
    with pytest.raises(WebhookAuthError):
        provider.parse_webhook({"Authorization": "Apikey wrong"}, sepay_body())
    with pytest.raises(WebhookAuthError):
        provider.parse_webhook({}, sepay_body())
    with pytest.raises(WebhookPayloadError):
        provider.parse_webhook({"Authorization": f"Apikey {API_KEY}"}, b"not json")


def test_sepay_ignores_outgoing():
    provider = SePayProvider(API_KEY)
    assert provider.parse_webhook({"Authorization": f"Apikey {API_KEY}"}, sepay_body(transferType="out")) == []


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("NAP100001", 100001),
        ("nap 100001 abc", 100001),
        ("MBVCB.123.NAP7654321.CT tu", 7654321),
        ("chuyen tien", None),
        ("NAP12", None),
    ],
)
def test_extract_user_id(content, expected):
    assert extract_user_id(content, "NAP") == expected


def _event(txn="1", amount=50_000, content="NAP100001"):
    return PaymentEvent(provider="sepay", txn_id=txn, amount=amount, content=content, raw={})


async def test_process_payment_credits_and_is_idempotent(session):
    user = await make_user(session, balance=1_000)
    result = await process_payment(session, _event(), prefix="NAP")
    assert result.status == ProcessStatus.CREDITED
    assert result.balance_after == 51_000

    again = await process_payment(session, _event(), prefix="NAP")
    assert again.status == ProcessStatus.DUPLICATE
    await session.refresh(user)
    assert user.balance == 51_000


async def test_unmatched_then_assign(session):
    user = await make_user(session)
    result = await process_payment(session, _event(content="ck tien"), prefix="NAP")
    assert result.status == ProcessStatus.UNMATCHED
    payment = (await session.execute(select(Payment))).scalar_one()
    assert payment.status == PaymentStatus.PENDING and payment.user_id is None

    assigned = await assign_payment(session, payment.id, user.id)
    assert assigned.status == ProcessStatus.CREDITED
    await session.refresh(user)
    assert user.balance == 50_000


async def test_unknown_user_is_unmatched(session):
    result = await process_payment(session, _event(content="NAP999999"), prefix="NAP")
    assert result.status == ProcessStatus.UNMATCHED


async def test_referral_bonus(session):
    referrer = await make_user(session, user_id=100000)
    user = await make_user(session, user_id=100001, referrer_id=referrer.id)
    from app.modules.shop.services import referral

    await referral.update_config(session, enabled=True, percent=5, basis="topup")
    result = await process_payment(session, _event(amount=100_000), prefix="NAP")
    assert result.referrer_id == referrer.id and result.referral_bonus == 5_000
    referrer = await session.get(User, referrer.id, populate_existing=True)
    assert referrer.balance == 5_000
    await session.refresh(user)
    assert user.balance == 100_000


def test_vietqr_url():
    url = vietqr_image_url("970422", "0123", 50000, "NAP1 x", "NGUYEN A")
    assert url.startswith("https://img.vietqr.io/image/970422-0123-compact2.png?")
    assert "amount=50000" in url and "addInfo=NAP1%20x" in url


def test_vietqr_payload_and_crc():
    from app.modules.shop.services.payment.vietqr import build_payload, crc16_ccitt, qr_png

    assert crc16_ccitt("123456789") == "29B1"  # vector chuẩn CRC-16/CCITT-FALSE
    payload = build_payload("970422", "0123456789", 50000, "DHAB12CD34")
    assert payload == (
        "000201010212"
        "38540010A000000727012400069704220110012345678902"
        "08QRIBFTTA"
        "5303704"
        "540550000"
        "5802VN"
        "62140810DHAB12CD34"
        "63040433"
    )
    # Không có số tiền -> QR tĩnh (01=11), nội dung có dấu được bỏ dấu
    static = build_payload("970436", "1012345678", None, "Nạp tiền!")
    assert "010211" in static and "54" not in static.split("5303704")[1][:2] and "Nap tien" in static
    assert qr_png("970422", "0123456789", 50000, "X").startswith(b"\x89PNG")
