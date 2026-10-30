from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from app.db import get_engine
from app.modules.accounts.platforms import PLATFORMS, Action, ActionResult, PlatformError, PlatformPlugin


def test_account_lifecycle(client):
    pw = client.post(
        "/api/accounts", json={"platform": "cursor", "email": "a@example.com", "credentials": {"password": "s3cret"}}
    ).json()
    oauth = client.post("/api/accounts", json={"platform": "gemini", "email": "b@example.com"}).json()

    # secrets are never listed, only flagged
    listed = {a["id"]: a for a in client.get("/api/accounts").json()}
    assert "password" not in listed[pw["id"]]
    assert listed[pw["id"]]["has_password"] is True
    assert listed[pw["id"]]["credentials"] == ["password"]
    assert listed[oauth["id"]]["has_password"] is False
    assert listed[pw["id"]]["validity"] == "unknown"
    assert listed[pw["id"]]["used_since"].endswith(("Z", "+00:00"))  # tz survives the SQLite round-trip

    assert client.get(f"/api/accounts/{pw['id']}/credentials/password").json() == {"value": "s3cret"}
    assert client.get(f"/api/accounts/{oauth['id']}/credentials/password").status_code == 404

    assert [a["id"] for a in client.get("/api/accounts?platform=gemini").json()] == [oauth["id"]]
    counts = client.get("/api/accounts/counts").json()
    assert counts["cursor"] == 1 and counts["gemini"] == 1 and counts["all"] == 2 and counts["grok"] == 0

    assert client.post(f"/api/accounts/{pw['id']}/logout").json()["state"] == "locked"

    assert client.post("/api/accounts/delete", json={"ids": [pw["id"], oauth["id"]]}).json() == {"deleted": 2}
    assert client.get("/api/accounts").json() == []
    assert client.get("/api/accounts/counts").json()["all"] == 0  # cache invalidated on delete


def test_credentials_encrypted_at_rest(client):
    a = client.post(
        "/api/accounts",
        json={
            "platform": "chatgpt",
            "email": "c@example.com",
            "credentials": {"password": "hunter2", "refresh_token": "rt-secret"},
        },
    ).json()
    with get_engine().connect() as conn:
        raw = conn.execute(
            text("select value from account_credential where account_id = :id"), {"id": a["id"]}
        ).scalars()
        values = list(raw)
    assert len(values) == 2
    assert all(v.startswith("enc:v1:") for v in values)
    assert not any("hunter2" in v or "rt-secret" in v for v in values)
    client.delete(f"/api/accounts/{a['id']}")


def test_credentials_set_replace_delete(client):
    a = client.post("/api/accounts", json={"platform": "kiro", "email": "d@example.com"}).json()
    url = f"/api/accounts/{a['id']}/credentials"

    assert client.put(f"{url}/refresh_token", json={"value": "one"}).json()["credentials"] == ["refresh_token"]
    assert client.put(f"{url}/refresh_token", json={"value": "two"}).json()["credentials"] == ["refresh_token"]
    assert client.get(f"{url}/refresh_token").json() == {"value": "two"}

    assert client.put(f"{url}/api_key", json={"value": "x"}).status_code == 422  # Kiro doesn't use one
    assert client.put(f"{url}/nope", json={"value": "x"}).status_code == 422
    assert client.delete(f"{url}/refresh_token").json()["credentials"] == []
    assert client.delete(f"{url}/refresh_token").status_code == 404

    # deleting the account takes its secrets with it
    client.put(f"{url}/access_token", json={"value": "x"})
    client.delete(f"/api/accounts/{a['id']}")
    with get_engine().connect() as conn:
        left = conn.execute(
            text("select count(*) from account_credential where account_id = :id"), {"id": a["id"]}
        ).scalar_one()
    assert left == 0


def test_input_validation(client):
    assert client.post("/api/accounts", json={"platform": "nope", "email": "a@example.com"}).status_code == 422
    assert client.post("/api/accounts", json={"platform": "grok", "email": "not-an-email"}).status_code == 422
    unused = {"platform": "grok", "email": "a@example.com", "credentials": {"api_key": "x"}}
    assert client.post("/api/accounts", json=unused).status_code == 422
    assert client.get("/api/accounts/missing/credentials/password").status_code == 404


def test_platforms_come_from_the_registry(client):
    listed = client.get("/api/accounts/platforms").json()
    assert [p["key"] for p in listed] == list(PLATFORMS)
    kiro = next(p for p in listed if p["key"] == "kiro")
    assert "refresh_token" in kiro["credentials"] and "totp_secret" in kiro["credentials"]
    assert kiro["actions"] == []
    assert [a["id"] for a in next(p for p in listed if p["key"] == "chatgpt")["actions"]] == ["check"]


@dataclass(frozen=True)
class FakePlugin(PlatformPlugin):
    async def run_action(self, action_id, account):
        if action_id == "check":
            assert account.credentials["refresh_token"] == "old"  # gets the decrypted secret
            return ActionResult(
                validity="valid",
                plan="premium",
                usage=42,
                expires_at=datetime(2030, 1, 1, tzinfo=UTC),
                credentials={"refresh_token": "rotated"},
                message="looks good",
            )
        if action_id == "safe_fail":
            raise PlatformError("Token expired")
        raise RuntimeError("boom token=SECRET")


@pytest.fixture
def fake(client, monkeypatch):
    plugin = FakePlugin(
        key="fake",
        label="Fake",
        color="#000000",
        credentials=("refresh_token",),
        actions=(
            Action("check", {"en": "Check"}),
            Action("safe_fail", {"en": "Fail"}),
            Action("crash", {"en": "Crash"}),
        ),
    )
    monkeypatch.setitem(PLATFORMS, "fake", plugin)
    a = client.post(
        "/api/accounts",
        json={"platform": "fake", "email": "f@example.com", "credentials": {"refresh_token": "old"}},
    ).json()
    yield a
    client.delete(f"/api/accounts/{a['id']}")


def test_new_plugin_needs_no_other_change(client, fake):
    assert client.get("/api/accounts/counts").json()["fake"] == 1
    listed = {p["key"]: p for p in client.get("/api/accounts/platforms").json()}
    assert [x["id"] for x in listed["fake"]["actions"]] == ["check", "safe_fail", "crash"]


def test_action_stores_what_the_plugin_reports(client, fake):
    r = client.post(f"/api/accounts/{fake['id']}/actions/check").json()
    assert r["message"] == "looks good"
    a = r["account"]
    assert (a["validity"], a["plan"], a["usage"]) == ("valid", "premium", 42)
    assert a["expires_at"].startswith("2030-01-01") and a["checked_at"] and a["check_error"] is None
    assert client.get(f"/api/accounts/{fake['id']}/credentials/refresh_token").json() == {"value": "rotated"}


def test_action_failures_are_kept_on_the_row(client, fake, caplog):
    r = client.post(f"/api/accounts/{fake['id']}/actions/safe_fail")
    assert r.status_code == 502 and r.json()["detail"] == "Token expired"
    row = next(a for a in client.get("/api/accounts").json() if a["id"] == fake["id"])
    assert row["check_error"] == "Token expired" and row["validity"] == "unknown"

    # an unknown exception may carry a secret: it must reach neither the client, the row nor the log
    r = client.post(f"/api/accounts/{fake['id']}/actions/crash")
    assert r.status_code == 502 and "SECRET" not in r.text
    row = next(a for a in client.get("/api/accounts").json() if a["id"] == fake["id"])
    assert row["check_error"] == "Action failed"
    assert "SECRET" not in caplog.text


def test_unknown_action_is_404(client, fake):
    assert client.post(f"/api/accounts/{fake['id']}/actions/nope").status_code == 404
    real = client.post("/api/accounts", json={"platform": "grok", "email": "g@example.com"}).json()
    assert client.post(f"/api/accounts/{real['id']}/actions/check").status_code == 404
    client.delete(f"/api/accounts/{real['id']}")
