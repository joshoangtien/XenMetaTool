from sqlalchemy import text

from app.db import get_engine


def test_account_lifecycle(client):
    pw = client.post(
        "/api/accounts", json={"platform": "cursor", "email": "a@example.com", "password": "s3cret"}
    ).json()
    oauth = client.post("/api/accounts", json={"platform": "gemini", "email": "b@example.com"}).json()

    # password is never listed, only flagged
    listed = {a["id"]: a for a in client.get("/api/accounts").json()}
    assert "password" not in listed[pw["id"]]
    assert listed[pw["id"]]["has_password"] is True
    assert listed[oauth["id"]]["has_password"] is False
    assert listed[pw["id"]]["used_since"].endswith(("Z", "+00:00"))  # tz survives the SQLite round-trip

    assert client.get(f"/api/accounts/{pw['id']}/password").json() == {"password": "s3cret"}
    assert client.get(f"/api/accounts/{oauth['id']}/password").status_code == 404

    assert [a["id"] for a in client.get("/api/accounts?platform=gemini").json()] == [oauth["id"]]
    counts = client.get("/api/accounts/counts").json()
    assert counts["cursor"] == 1 and counts["gemini"] == 1 and counts["all"] == 2 and counts["grok"] == 0

    assert client.post(f"/api/accounts/{pw['id']}/sync").json()["synced_at"] is not None
    assert client.post(f"/api/accounts/{pw['id']}/logout").json()["state"] == "locked"

    assert client.post("/api/accounts/delete", json={"ids": [pw["id"], oauth["id"]]}).json() == {"deleted": 2}
    assert client.get("/api/accounts").json() == []
    assert client.get("/api/accounts/counts").json()["all"] == 0  # cache invalidated on delete


def test_password_encrypted_at_rest(client):
    a = client.post("/api/accounts", json={"platform": "grok", "email": "c@example.com", "password": "hunter2"}).json()
    with get_engine().connect() as conn:
        raw = conn.execute(text("select password from account where id = :id"), {"id": a["id"]}).scalar_one()
    assert raw.startswith("enc:v1:") and "hunter2" not in raw
    client.delete(f"/api/accounts/{a['id']}")


def test_input_validation(client):
    assert client.post("/api/accounts", json={"platform": "nope", "email": "a@example.com"}).status_code == 422
    assert client.post("/api/accounts", json={"platform": "grok", "email": "not-an-email"}).status_code == 422
    assert client.get("/api/accounts/missing/password").status_code == 404
