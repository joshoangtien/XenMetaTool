import importlib
import itertools
from collections import defaultdict
from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.mail import service
from app.modules.mail.parse import detect
from app.modules.mail.providers import ProviderMessage, ProviderSession
from app.modules.mail.providers.guerrilla import DOMAINS, GuerrillaProvider

DOMAIN = "sharklasers.com"
mail_router = importlib.import_module("app.modules.mail.router")  # the package re-exports `router` (the APIRouter)


class FakeProvider:
    name = "guerrilla"
    domains = DOMAINS

    def __init__(self) -> None:
        self.inboxes: dict[str, list[ProviderMessage]] = defaultdict(list)
        self.ids = itertools.count(100)
        self.n = itertools.count(1)
        self.checks = 0

    async def create(self, local_part=None):
        n = next(self.n)
        return ProviderSession(f"{local_part or f'rand{n}'}@guerrillamailblock.com", f"sid-{n}")

    async def check(self, sid, local_part, seq):
        self.checks += 1
        return [m for m in self.inboxes[local_part] if int(m.id) > seq], sid

    async def fetch(self, sid, message_id):
        return next(m for msgs in self.inboxes.values() for m in msgs if m.id == message_id)

    async def forget(self, sid, address):
        pass

    def deliver(self, local, subject, body="<p>hi</p>", sender="noreply@service.example"):
        mid = str(next(self.ids))
        self.inboxes[local].append(ProviderMessage(mid, sender, subject, body[:50], datetime.now(UTC), body))
        return mid


@pytest.fixture
def fake(monkeypatch):
    p = FakeProvider()
    monkeypatch.setattr(service, "get_provider", lambda name="guerrilla": p)
    monkeypatch.setattr(mail_router, "get_provider", lambda name="guerrilla": p)
    monkeypatch.setattr(service, "MIN_CHECK_INTERVAL", service.timedelta(0))
    return p


def _create(c, **body):
    r = c.post("/api/mail/boxes", json={"domain": DOMAIN, **body})
    assert r.status_code == 201, r.text
    return r.json()


def test_parse_detects_codes():
    assert detect("Your verification code", "Use 482913 to sign in") == (True, "482913")
    assert detect("Mã xác minh", "Mã của bạn là AB12CD") == (True, "AB12CD")
    assert detect("Confirm your email", "Code: 7731, valid until 2026") == (True, "7731")
    assert detect("Weekly newsletter", "Deals 123456") == (False, None)


def test_parse_detects_dashed_codes():
    assert detect("Your code", "Use 123-456 to sign in") == (True, "123-456")
    assert detect("Your code", "Use 123–456 to sign in") == (True, "123-456")  # en dash
    assert detect("Your code", "Use 1-2-3-4-5-6") == (True, "1-2-3-4-5-6")
    assert detect("Your code", "code: 12-34-56") == (True, "12-34-56")
    # keyword and code only in the body
    assert detect("Welcome", "Thanks", "<p>Your code is <b>654-321</b></p>") == (True, "654-321")


def test_parse_ignores_lookalikes():
    assert detect("Your code", "Paid 123456.78") == (True, None)
    assert detect("Your code", "Colour #123456, see /123456/") == (True, None)
    assert detect("Your code", "Call 0912-345-678") == (True, None)
    assert detect("Your code", "Sent on 2026-10-30 at 10-30-26") == (True, None)
    # marketing mail mentioning "code" in the body is not a verification mail
    assert detect("Sale", "Deals", "<p>Use promo code SAVE20 near 700000</p>") == (False, None)


def test_create_random_and_custom(client, fake):
    assert DOMAIN in client.get("/api/mail/domains").json()
    rand = _create(client)
    assert rand["address"].endswith(f"@{DOMAIN}") and rand["share_url"] is None and rand["note"] == ""
    custom = _create(client, local_part="My.Box ")
    assert custom["address"] == f"my.box@{DOMAIN}"
    assert client.post("/api/mail/boxes", json={"domain": "evil.com"}).json()["code"] == "bad_domain"
    assert (
        client.post("/api/mail/boxes", json={"domain": DOMAIN, "local_part": "bad name!"}).json()["code"]
        == "bad_local_part"
    )
    ids = [b["id"] for b in client.get("/api/mail/boxes").json()]
    assert {rand["id"], custom["id"]} <= set(ids)


def test_refresh_read_star_filters(client, fake):
    box = _create(client, local_part="inbox1")
    fake.deliver("inbox1", "Your verification code", "<p>Use <b>482913</b></p>")
    fake.deliver("inbox1", "Hello there", "<script>alert(1)</script><p>news</p>")
    r = client.post(f"/api/mail/boxes/{box['id']}/refresh").json()
    assert r["added"] == 2 and r["unread"] == 2
    assert client.post(f"/api/mail/boxes/{box['id']}/refresh").json()["added"] == 0  # no duplicates

    msgs = client.get(f"/api/mail/boxes/{box['id']}/messages").json()
    verif = [m for m in msgs if m["is_verification"]]
    assert len(verif) == 1 and verif[0]["code"] == "482913" and "body" not in verif[0]
    assert len(client.get(f"/api/mail/boxes/{box['id']}/messages?filter=verification").json()) == 1
    assert len(client.get(f"/api/mail/boxes/{box['id']}/messages?q=hello").json()) == 1

    detail = client.get(f"/api/mail/boxes/{box['id']}/messages/{verif[0]['id']}").json()
    assert "482913" in detail["body"] and detail["read"] is True
    assert client.get(f"/api/mail/boxes/{box['id']}").json()["unread"] == 1
    client.patch(f"/api/mail/boxes/{box['id']}/messages/{verif[0]['id']}", json={"starred": True})
    assert len(client.get(f"/api/mail/boxes/{box['id']}/messages?filter=starred").json()) == 1


def test_note_domain_delete(client, fake):
    box = _create(client)
    upd = client.patch(f"/api/mail/boxes/{box['id']}", json={"note": "for github", "domain": "grr.la"}).json()
    assert upd["note"] == "for github" and upd["address"].endswith("@grr.la")
    assert client.delete(f"/api/mail/boxes/{box['id']}").status_code == 204
    assert client.get(f"/api/mail/boxes/{box['id']}").status_code == 404


def test_mailboxes_are_private(client, make_user, fake):
    box = _create(client)
    other = make_user(["user"])
    assert other.get(f"/api/mail/boxes/{box['id']}").status_code == 404
    assert other.get(f"/api/mail/boxes/{box['id']}/messages").status_code == 404
    assert make_user(["viewer"]).get("/api/mail/boxes").status_code == 403


def test_guest_share_link(client, fake):
    box = _create(client, local_part="shared1")
    client.patch(f"/api/mail/boxes/{box['id']}", json={"note": "private note"})
    fake.deliver("shared1", "Welcome")
    client.post(f"/api/mail/boxes/{box['id']}/refresh")

    url = client.post(f"/api/mail/boxes/{box['id']}/share").json()["share_url"]
    key = url.split("k=")[1]
    assert client.get(f"/api/mail/boxes/{box['id']}").json()["share_url"] == url  # owner can show the QR again

    guest = TestClient(app)
    h = {"X-Share-Key": key}
    info = guest.get("/api/mail/shared", headers=h).json()
    assert info["address"] == f"shared1@{DOMAIN}" and "note" not in info and "share_url" not in info
    msgs = guest.get("/api/mail/shared/messages", headers=h).json()
    assert len(msgs) == 1
    assert guest.get(f"/api/mail/shared/messages/{msgs[0]['id']}", headers=h).json()["subject"] == "Welcome"
    assert client.get(f"/api/mail/boxes/{box['id']}").json()["unread"] == 1  # guest reads don't change state
    fake.deliver("shared1", "Second")
    assert guest.post("/api/mail/shared/refresh", headers=h).json()["added"] == 1

    # guests can't do owner things
    assert guest.get(f"/api/mail/boxes/{box['id']}", headers=h).status_code == 401
    # rotating kills the old link; disabling kills all
    new_key = client.post(f"/api/mail/boxes/{box['id']}/share").json()["share_url"].split("k=")[1]
    assert guest.get("/api/mail/shared", headers=h).status_code == 404
    assert guest.get("/api/mail/shared", headers={"X-Share-Key": new_key}).status_code == 200
    client.delete(f"/api/mail/boxes/{box['id']}/share")
    assert guest.get("/api/mail/shared", headers={"X-Share-Key": new_key}).status_code == 404
    assert guest.get("/api/mail/shared").status_code == 404


async def test_background_poll_is_throttled(client, fake, monkeypatch):
    monkeypatch.setattr(service, "MIN_CHECK_INTERVAL", service.timedelta(seconds=60))
    box = _create(client)  # creation does one forced check
    before = fake.checks
    for _ in range(3):
        await service.refresh(box["id"])  # what the poller calls
    assert fake.checks == before


def test_explicit_refresh_is_rate_limited(client, fake):
    box = _create(client)
    codes = [client.post(f"/api/mail/boxes/{box['id']}/refresh").status_code for _ in range(32)]
    assert codes.count(200) == 30 and codes[-1] == 429


def test_plan_limit(make_user, fake):
    u = make_user(["user"])
    for _ in range(10):
        _create(u)
    assert u.post("/api/mail/boxes", json={"domain": DOMAIN}).json()["code"] == "mailbox_limit"


# ---- the real Guerrilla adapter against a mocked HTTP API ----


async def test_guerrilla_adapter_parses_and_rebinds():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        q = dict(request.url.params)
        calls.append(q["f"])
        if q["f"] == "get_email_address":
            return httpx.Response(200, json={"email_addr": "zzrandom@guerrillamailblock.com", "sid_token": "s1"})
        if q["f"] == "set_email_user":
            return httpx.Response(
                200, json={"email_addr": f"{q['email_user']}@guerrillamailblock.com", "sid_token": "s2"}
            )
        if q["f"] == "check_email":
            if q["sid_token"] == "expired":  # provider handed out a fresh random inbox
                return httpx.Response(
                    200, json={"list": [], "email": "other@guerrillamailblock.com", "sid_token": "s9"}
                )
            item = {
                "mail_id": "42",
                "mail_from": "a&amp;b@x.io",
                "mail_subject": "Hi &lt;3",
                "mail_timestamp": "1793344434",
            }
            return httpx.Response(200, json={"list": [item], "email": "abc@guerrillamailblock.com", "sid_token": "s3"})
        if q["f"] == "fetch_email":
            return httpx.Response(200, json={"mail_id": "42", "mail_body": "<p>body</p>", "mail_subject": "Hi"})
        return httpx.Response(404)

    g = GuerrillaProvider(
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)), url="https://api.test/ajax.php"
    )
    session = await g.create("abc")
    assert session == ProviderSession("abc@guerrillamailblock.com", "s2")
    msgs, sid = await g.check("expired", "abc", 0)  # → rebinds to "abc" and checks again
    assert calls[-3:] == ["get_email_address", "set_email_user", "check_email"]
    assert sid == "s3" and msgs[0].sender == "a&b@x.io" and msgs[0].subject == "Hi <3"
    assert (await g.fetch(sid, "42")).body == "<p>body</p>"


async def test_guerrilla_adapter_errors():
    from app.modules.mail.providers import ProviderError

    g = GuerrillaProvider(
        client=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(503))), url="https://api.test/"
    )
    with pytest.raises(ProviderError):
        await g.create()
