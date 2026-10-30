from datetime import timedelta

from app.db import session_scope, utcnow
from app.modules.auth.models import User
from app.modules.licenses import keys


def _gen(client, **body):
    r = client.post("/api/licenses", json={"plan": "pro", "duration_days": 30, **body})
    assert r.status_code == 201, r.text
    return r.json()


def test_key_format_and_normalization():
    k = keys.generate()
    assert k.startswith("XENM-") and len(k) == 28
    body = keys.normalize(k)
    assert keys.normalize(k.lower().replace("-", " ")) == body
    assert keys.normalize("XENM-OOOOO-IIIII-LLLLL-00000") == "00000111111111100000"
    assert keys.normalize("garbage") is None


def test_generate_redeem_and_extend(client, make_user):
    out = _gen(client, count=2)
    assert len(out["keys"]) == 2 and "key_hash" not in out["items"][0]
    listed = client.get("/api/licenses").json()["items"]
    assert all(k["display"].endswith("…") for k in listed)  # plaintext never listed

    u = make_user(["user"])
    r = u.post("/api/licenses/redeem", json={"key": out["keys"][0].lower()})
    assert r.status_code == 200 and r.json()["plan"] == "pro"
    me = u.get("/api/auth/me").json()
    assert me["plan"]["id"] == "pro" and "accounts.bulk" in me["plan"]["features"]
    first_expiry = me["plan"]["expires_at"]

    # same key twice → refused; a second pro key extends the expiry
    assert u.post("/api/licenses/redeem", json={"key": out["keys"][0]}).status_code in (400, 409)
    assert u.post("/api/licenses/redeem", json={"key": out["keys"][1]}).status_code == 200
    assert u.get("/api/auth/me").json()["plan"]["expires_at"] > first_expiry


def test_max_uses_revoke_expiry(client, make_user):
    key = _gen(client, max_uses=1)["keys"][0]
    a, b = make_user(["user"]), make_user(["user"])
    assert a.post("/api/licenses/redeem", json={"key": key}).status_code == 200
    assert b.post("/api/licenses/redeem", json={"key": key}).json()["code"] == "invalid_key"

    revoked = _gen(client)
    client.post(f"/api/licenses/{revoked['items'][0]['id']}/revoke")
    assert b.post("/api/licenses/redeem", json={"key": revoked["keys"][0]}).json()["code"] == "invalid_key"

    stale = _gen(client, expires_at=(utcnow() - timedelta(days=1)).isoformat())
    assert b.post("/api/licenses/redeem", json={"key": stale["keys"][0]}).json()["code"] == "invalid_key"
    assert b.post("/api/licenses/redeem", json={"key": "XENM-AAAAA-AAAAA-AAAAA-AAAAA"}).json()["code"] == "invalid_key"


def test_no_downgrade_and_plan_expiry(client, make_user):
    u = make_user(["user"], plan="business")
    key = _gen(client)["keys"][0]
    assert u.post("/api/licenses/redeem", json={"key": key}).json()["code"] == "downgrade"

    uid = u.get("/api/auth/me").json()["id"]
    with session_scope() as s:
        user = s.get(User, uid)
        user.plan_expires_at = utcnow() - timedelta(seconds=1)
        s.add(user)
        s.commit()
    client.patch(f"/api/users/{uid}", json={"name": "x"})  # invalidate cached principal
    assert u.get("/api/auth/me").json()["plan"]["id"] == "free"


def test_only_admins_generate(make_user):
    u = make_user(["user"])
    assert u.post("/api/licenses", json={"plan": "pro"}).status_code == 403
    assert u.get("/api/licenses").status_code == 403
    assert u.get("/api/licenses/plans").status_code == 200


def test_cannot_generate_free_keys(client):
    assert client.post("/api/licenses", json={"plan": "free"}).json()["code"] == "bad_plan"


def test_plan_limit_on_bulk_delete(make_user):
    u = make_user(["admin"], plan="free")
    r = u.post("/api/accounts/delete", json={"ids": [f"id{i}" for i in range(51)]})
    assert r.status_code == 402
