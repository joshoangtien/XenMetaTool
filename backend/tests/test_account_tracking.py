import base64
import json
import time

import httpx
import pytest
from sqlmodel import delete

from app.db import session_scope
from app.modules.accounts import totp
from app.modules.accounts.models import Account
from app.modules.accounts.platforms import chatgpt
from tests.conftest import wait_for

RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # "12345678901234567890", the RFC 6238 test key


def wipe():
    with session_scope() as s:
        s.exec(delete(Account))
        s.commit()


@pytest.fixture(autouse=True)
def empty(client):
    wipe()
    yield
    wipe()


def add(client, **body):
    r = client.post("/api/accounts", json={"platform": "grok", "email": "a@example.com", **body})
    assert r.status_code == 200, r.text
    return r.json()


def row(client, account_id):
    return next(a for a in client.get("/api/accounts").json() if a["id"] == account_id)


# ---- status by hand ----


def test_marking_counts_as_a_check(client):
    a = add(client)
    assert a["validity"] == "unknown" and a["checked_at"] is None and a["last_alive_at"] is None

    alive = client.patch(f"/api/accounts/{a['id']}", json={"validity": "valid"}).json()
    assert alive["validity"] == "valid" and alive["checked_at"] and alive["last_alive_at"]

    banned = client.patch(f"/api/accounts/{a['id']}", json={"validity": "banned", "status_reason": "Locked"}).json()
    assert banned["validity"] == "banned" and banned["status_reason"] == "Locked"
    assert banned["last_alive_at"] == alive["last_alive_at"]  # still when it was last seen alive


def test_patch_keeps_what_it_does_not_mention(client):
    a = add(client, tags=["batch1"], note="from Linh")
    client.patch(f"/api/accounts/{a['id']}", json={"validity": "valid"})
    after = row(client, a["id"])
    assert after["tags"] == ["batch1"] and after["note"] == "from Linh"

    after = client.patch(f"/api/accounts/{a['id']}", json={"tags": [" b ", "b", ""], "note": ""}).json()
    assert after["tags"] == ["b"] and after["note"] == "" and after["validity"] == "valid"
    assert client.patch(f"/api/accounts/{a['id']}", json={"validity": "nope"}).status_code == 422


def test_bulk_update(client):
    a = add(client, email="a@example.com", tags=["old", "keep"])
    b = add(client, email="b@example.com")
    r = client.post(
        "/api/accounts/bulk-update",
        json={"ids": [a["id"], b["id"], "gone"], "validity": "banned", "add_tags": ["new"], "remove_tags": ["old"]},
    )
    assert r.json() == {"updated": 2}
    assert row(client, a["id"])["tags"] == ["keep", "new"]
    assert row(client, b["id"])["tags"] == ["new"]
    assert {row(client, x["id"])["validity"] for x in (a, b)} == {"banned"}


def test_bulk_update_rules(client, make_user):
    a = add(client)
    viewer = make_user(["viewer"])
    assert viewer.post("/api/accounts/bulk-update", json={"ids": [a["id"]]}).status_code == 403
    assert viewer.patch(f"/api/accounts/{a['id']}", json={"note": "x"}).status_code == 403
    too_many = {"ids": [f"x{i}" for i in range(51)]}
    assert make_user(["user"]).post("/api/accounts/bulk-update", json=too_many).status_code == 402
    assert client.post("/api/accounts/bulk-update", json={"ids": []}).status_code == 422


# ---- 2FA ----


@pytest.mark.parametrize(
    ("at", "code"), [(59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")]
)
def test_totp_matches_the_rfc(at, code):
    assert totp.code_at(RFC_SECRET, at)[0] == code


def test_totp_remaining():
    assert totp.code_at(RFC_SECRET, 60)[1] == 30
    assert totp.code_at(RFC_SECRET, 89)[1] == 1


@pytest.mark.parametrize(
    "raw",
    [
        RFC_SECRET,
        RFC_SECRET.lower(),
        "gezd gnbv gy3t qojq gezd gnbv gy3t qojq",
        f"otpauth://totp/x:a@example.com?secret={RFC_SECRET}&issuer=x",
    ],
)
def test_totp_accepts_what_people_paste(raw):
    assert totp.normalize(raw) == RFC_SECRET


@pytest.mark.parametrize("raw", ["not base32!!", "", "1", "otpauth://totp/x?issuer=y"])
def test_totp_rejects_junk_without_echoing_it(raw):
    with pytest.raises(ValueError) as e:
        totp.normalize(raw)
    assert not raw or raw not in str(e.value)


def test_totp_endpoint(client, make_user):
    a = add(client, credentials={"totp_secret": RFC_SECRET.lower()})
    assert a["credentials"] == ["totp_secret"]
    r = client.get(f"/api/accounts/{a['id']}/totp").json()
    assert len(r["code"]) == 6 and 1 <= r["remaining"] <= 30
    assert r["code"] in {totp.code_at(RFC_SECRET, time.time() - d)[0] for d in (0, 5)}  # may cross a period

    assert make_user(["user"]).get(f"/api/accounts/{a['id']}/totp").status_code == 403
    assert client.get(f"/api/accounts/{add(client, email='b@example.com')['id']}/totp").status_code == 404


def test_bad_totp_secret_is_refused(client):
    bad = {"platform": "grok", "email": "a@example.com", "credentials": {"totp_secret": "!!"}}
    assert client.post("/api/accounts", json=bad).status_code == 422
    a = add(client)
    url = f"/api/accounts/{a['id']}/credentials/totp_secret"
    assert client.put(url, json={"value": "!!"}).status_code == 422
    assert client.put(url, json={"value": RFC_SECRET.lower()}).status_code == 200
    assert client.get(url).json() == {"value": RFC_SECRET}


# ---- import as lines ----


def lines(client, content, columns, path="preview", **extra):
    url = "/api/accounts/import" + ("/preview" if path == "preview" else "")
    body = {"format": "lines", "content": content, "columns": columns, "platform": "chatgpt", **extra}
    return client.post(url, json=body)


COLUMNS = ["email", "password", "totp_secret", "recovery_email", "note"]


def test_import_lines(client):
    content = (
        f"a@example.com|pw-a|{RFC_SECRET}|rec@example.com|batch A\n"
        "\n"
        "b@example.com|pw-b\n"
        f"c@example.com|pw-c|{RFC_SECRET}|rec@example.com|note|extra cell\n"
        "not-an-email|pw|\n"
        "d@example.com|pw-d|bad secret!!\n"
    )
    p = lines(client, content, COLUMNS).json()
    assert (p["total"], p["new"], p["invalid"]) == (5, 3, 2)
    assert [e["line"] for e in p["errors"]] == [5, 6]
    assert p["ignored_columns"] == ["#6"]
    assert "bad secret" not in json.dumps(p)

    assert lines(client, content, COLUMNS, path="import").json()["created"] == 3
    rows = {a["email"]: a for a in client.get("/api/accounts").json()}
    assert rows["a@example.com"]["platform"] == "chatgpt" and rows["a@example.com"]["note"] == "batch A"
    assert sorted(rows["a@example.com"]["credentials"]) == ["password", "recovery_email", "totp_secret"]
    assert rows["b@example.com"]["credentials"] == ["password"]
    url = f"/api/accounts/{rows['a@example.com']['id']}/credentials/password"
    assert client.get(url).json() == {"value": "pw-a"}


def test_import_lines_other_separator_ignore_and_two_notes(client):
    columns = ["ignore", "email", "note", "password", "note", "tags"]
    content = "123:a@example.com:left:pw:right:x;y\n"
    assert lines(client, content, columns, path="import", separator=":").json()["created"] == 1
    a = client.get("/api/accounts").json()[0]
    assert a["note"] == "left | right" and a["tags"] == ["x", "y"]


def test_import_lines_needs_platform_and_email_column(client):
    assert lines(client, "x", ["password"]).status_code == 422
    assert lines(client, "x", ["email", "nope"]).status_code == 422
    assert lines(client, "x", ["email"], platform=None).status_code == 422
    # a platform that doesn't exist fails per row, like any other bad value
    assert lines(client, "a@example.com", ["email"], platform="nope").json()["invalid"] == 1


def test_export_lines_round_trips_the_accounts(client):
    add(client, credentials={"password": "pw", "totp_secret": RFC_SECRET}, platform="chatgpt")
    assert client.post("/api/accounts/export", json={"format": "lines"}).text == "a@example.com\n"

    text = client.post("/api/accounts/export", json={"format": "lines", "include_secrets": True}).text
    assert text.startswith(f"a@example.com|pw|{RFC_SECRET}|")
    wipe()
    assert lines(client, text, ["email", "password", "totp_secret"], path="import").json()["created"] == 1
    a = client.get("/api/accounts").json()[0]
    assert client.get(f"/api/accounts/{a['id']}/credentials/totp_secret").json() == {"value": RFC_SECRET}


def test_tags_and_status_survive_csv_and_json(client):
    a = add(client, tags=["x", "y z"], note="=note")
    client.patch(f"/api/accounts/{a['id']}", json={"validity": "banned", "status_reason": "Locked"})
    before = row(client, a["id"])
    for fmt in ("csv", "json"):
        content = client.post("/api/accounts/export", json={"format": fmt}).content.decode("utf-8-sig")
        wipe()
        assert client.post("/api/accounts/import", json={"format": fmt, "content": content}).json()["created"] == 1
        after = client.get("/api/accounts").json()[0]
        assert {k: v for k, v in after.items() if k != "id"} == {k: v for k, v in before.items() if k != "id"}


# ---- ChatGPT ----


def jwt(**claims) -> str:
    def part(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")

    return f"{part({'alg': 'none'})}.{part(claims)}.sig"


@pytest.fixture
def openai(monkeypatch):
    """Stands in for api.openai.com. Nothing leaves this machine."""
    state = {"status": 200, "error": None, "requests": []}

    def handler(request):
        state["requests"].append(request)
        if state["error"]:
            raise state["error"]
        return httpx.Response(state["status"], json={})

    monkeypatch.setattr(
        chatgpt, "_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler), timeout=1)
    )
    return state


def check(client, **credentials):
    a = add(client, platform="chatgpt", credentials=credentials)
    return a["id"], client.post(f"/api/accounts/{a['id']}/actions/check")


def test_unexpired_token_is_no_proof_of_life(client, openai):
    exp = int(time.time()) + 3600
    _, r = check(client, access_token=jwt(exp=exp, **{chatgpt.AUTH_CLAIM: {"chatgpt_plan_type": "plus"}}))
    a = r.json()["account"]
    assert a["validity"] == "unknown" and a["plan"] == "premium" and a["expires_at"] and a["last_alive_at"] is None
    assert openai["requests"] == []  # read locally


def test_expired_token(client, openai):
    _, r = check(client, access_token=jwt(exp=int(time.time()) - 60))
    assert r.json()["account"]["validity"] == "expired"


def test_api_key_works(client, openai):
    _, r = check(client, api_key="sk-test")
    a = r.json()["account"]
    assert a["validity"] == "valid" and a["last_alive_at"]
    assert openai["requests"][0].headers["Authorization"] == "Bearer sk-test"
    assert str(openai["requests"][0].url) == chatgpt.MODELS_URL


def test_api_key_refused(client, openai):
    openai["status"] = 401
    _, r = check(client, api_key="sk-test")
    assert r.status_code == 200 and r.json()["account"]["validity"] == "invalid"


@pytest.mark.parametrize("status", [429, 503, 403])
def test_other_answers_say_nothing_about_the_key(client, openai, status):
    openai["status"] = status
    account_id, r = check(client, api_key="sk-test")
    assert r.status_code == 502 and "sk-test" not in r.text
    a = row(client, account_id)
    assert a["validity"] == "unknown" and a["check_error"]  # not called dead for a hiccup


def test_network_failure_keeps_the_status(client, openai):
    openai["error"] = httpx.ConnectError("down")
    account_id, r = check(client, api_key="sk-test")
    assert r.status_code == 502
    assert row(client, account_id)["validity"] == "unknown"


def test_password_alone_cannot_be_checked(client, openai):
    account_id, r = check(client, password="pw")
    assert r.status_code == 502 and "API key" in r.json()["detail"]
    assert openai["requests"] == []
    assert row(client, account_id)["validity"] == "unknown"


def test_malformed_token(client, openai):
    _, r = check(client, access_token="not-a-jwt")
    assert r.status_code == 502 and "not-a-jwt" not in r.text


def test_bulk_check_skips_banned_accounts(client, openai):
    ok = add(client, platform="chatgpt", email="ok@example.com", credentials={"api_key": "k"})
    banned = add(client, platform="chatgpt", email="b@example.com", credentials={"api_key": "k"})
    client.patch(f"/api/accounts/{banned['id']}", json={"validity": "banned"})
    r = client.post("/api/accounts/actions/check", json={"ids": [ok["id"], banned["id"]]}).json()
    assert r["skipped"] == 1
    wait_for(lambda: row(client, ok["id"])["validity"] == "valid", timeout=8)
    assert row(client, banned["id"])["validity"] == "banned"
    assert len(openai["requests"]) == 1
