def test_health_is_public(anon):
    client = anon
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_security_headers(anon):
    client = anon
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"


def test_unknown_host_rejected(anon):
    client = anon
    # DNS-rebinding protection: a page on evil.example resolving to 127.0.0.1 must not reach the API
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400


def test_info_lists_modules(client):
    info = client.get("/api/system/info").json()
    assert {"system", "accounts", "tasks"} <= set(info["modules"])
    assert info["env"] == "test"


def test_settings_roundtrip_and_validation(client):
    settings = client.get("/api/settings").json()
    assert {"concurrency", "proxy", "log_level"} <= set(settings)
    assert client.put("/api/settings", json={"concurrency": "4"}).json() == {"ok": True}
    assert client.get("/api/settings").json()["concurrency"] == "4"
    # arbitrary keys can't be smuggled into the settings table
    assert client.put("/api/settings", json={"evil": "1"}).status_code == 422
    assert client.put("/api/settings", json={"proxy": "x" * 3000}).status_code == 422
    client.put("/api/settings", json={"concurrency": "2"})


def test_settings_include_module_defaults(client):
    assert client.get("/api/settings").json()["auth.registration"] in ("open", "closed")
