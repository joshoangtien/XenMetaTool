def test_viewer_is_read_only(make_user):
    v = make_user(["viewer"])
    assert v.get("/api/accounts").status_code == 200
    assert v.post("/api/accounts", json={"platform": "grok", "email": "x@example.com"}).status_code == 403
    assert v.post("/api/tasks", json={}).status_code == 403
    assert v.put("/api/settings", json={"concurrency": "3"}).status_code == 403
    assert v.get("/api/users").status_code == 403


def test_user_cannot_reveal_passwords_or_delete(client, make_user):
    a = client.post(
        "/api/accounts", json={"platform": "grok", "email": "p@example.com", "credentials": {"password": "pw"}}
    ).json()
    u = make_user(["user"])
    assert u.get(f"/api/accounts/{a['id']}/credentials/password").status_code == 403
    assert u.delete(f"/api/accounts/{a['id']}").status_code == 403
    assert client.get(f"/api/accounts/{a['id']}/credentials/password").status_code == 200
    client.delete(f"/api/accounts/{a['id']}")


def test_custom_role_and_escalation_guard(client, make_user):
    perms = {p["code"] for p in client.get("/api/permissions").json()}
    assert {"accounts.delete", "users.write", "licenses.write"} <= perms

    role = client.post(
        "/api/roles", json={"name": "support", "permissions": ["users.read", "users.write", "roles.read", "accounts.*"]}
    ).json()
    assert role["permissions"] == ["accounts.*", "roles.read", "users.read", "users.write"]
    assert client.post("/api/roles", json={"name": "bad", "permissions": ["nope.nothing"]}).status_code == 422

    client.post("/api/roles", json={"name": "acct-reader", "permissions": ["accounts.read"]})
    client.post("/api/roles", json={"name": "acct-writer", "permissions": ["accounts.read", "accounts.write"]})
    support = make_user(["support"])
    target = client.post(
        "/api/users", json={"email": "t@example.com", "password": "target-passphrase", "roles": ["acct-reader"]}
    ).json()
    # can hand out roles within its own permissions…
    assert support.patch(f"/api/users/{target['id']}", json={"roles": ["acct-writer"]}).status_code == 200
    # …but not admin (it would gain '*'), nor `user` (tasks.* — support doesn't have it)
    assert support.patch(f"/api/users/{target['id']}", json={"roles": ["admin"]}).json()["code"] == "escalation"
    assert support.patch(f"/api/users/{target['id']}", json={"roles": ["user"]}).json()["code"] == "escalation"
    # and cannot create a role with permissions it lacks
    assert support.post("/api/roles", json={"name": "x", "permissions": ["*"]}).status_code == 403


def test_role_change_applies_immediately(client, make_user):
    v = make_user(["viewer"])
    assert v.post("/api/tasks", json={}).status_code == 403
    uid = v.get("/api/auth/me").json()["id"]
    client.patch(f"/api/users/{uid}", json={"roles": ["user"]})
    assert "tasks.run" in v.get("/api/auth/me").json()["permissions"]


def test_system_roles_protected(client):
    roles = {r["name"]: r for r in client.get("/api/roles").json()}
    assert roles["admin"]["permissions"] == ["*"]
    assert (
        client.put(f"/api/roles/{roles['admin']['id']}", json={"name": "admin", "permissions": []}).status_code == 400
    )
    assert client.delete(f"/api/roles/{roles['user']['id']}").status_code == 400


def test_last_admin_cannot_be_removed(client):
    me = client.get("/api/auth/me").json()
    admins = [u for u in client.get("/api/users?limit=200").json()["items"] if "admin" in u["roles"] and u["is_active"]]
    if len(admins) == 1:
        assert client.patch(f"/api/users/{me['id']}", json={"roles": ["user"]}).json()["code"] == "last_admin"
    assert client.patch(f"/api/users/{me['id']}", json={"is_active": False}).json()["code"] == "self_disable"


def test_disabling_user_kills_sessions(client, make_user):
    u = make_user(["user"])
    uid = u.get("/api/auth/me").json()["id"]
    client.patch(f"/api/users/{uid}", json={"is_active": False})
    assert u.get("/api/auth/me").status_code == 401
