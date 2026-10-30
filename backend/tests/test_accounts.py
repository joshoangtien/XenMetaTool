from fastapi.testclient import TestClient

from app.main import app


def test_account_lifecycle():
    with TestClient(app) as c:
        pw = c.post("/api/accounts", json={"platform": "cursor", "email": "a@example.com", "password": "s3cret"}).json()
        oauth = c.post("/api/accounts", json={"platform": "gemini", "email": "b@example.com"}).json()

        # password is never listed, only flagged
        listed = {a["id"]: a for a in c.get("/api/accounts").json()}
        assert "password" not in listed[pw["id"]]
        assert listed[pw["id"]]["has_password"] is True
        assert listed[oauth["id"]]["has_password"] is False
        assert listed[pw["id"]]["used_since"].endswith(("Z", "+00:00"))  # tz survives the SQLite round-trip

        assert c.get(f"/api/accounts/{pw['id']}/password").json() == {"password": "s3cret"}
        assert c.get(f"/api/accounts/{oauth['id']}/password").status_code == 404

        assert [a["id"] for a in c.get("/api/accounts?platform=gemini").json()] == [oauth["id"]]
        counts = c.get("/api/accounts/counts").json()
        assert counts["cursor"] == 1 and counts["gemini"] == 1 and counts["all"] == 2 and counts["grok"] == 0

        assert c.post(f"/api/accounts/{pw['id']}/sync").json()["synced_at"] is not None
        assert c.post(f"/api/accounts/{pw['id']}/logout").json()["state"] == "locked"

        assert c.post("/api/accounts/delete", json={"ids": [pw["id"], oauth["id"]]}).json() == {"deleted": 2}
        assert c.get("/api/accounts").json() == []
