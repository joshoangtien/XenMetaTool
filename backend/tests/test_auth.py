from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text

from app.core.config import get_settings
from app.db import get_engine
from app.main import app
from app.services import mailer
from tests.conftest import ADMIN_EMAIL, PASSWORD, login

WEB = {"X-XM-Client": "web"}


def test_routes_require_login(anon):
    assert anon.get("/api/accounts").status_code == 401
    assert anon.get("/api/events").status_code == 401
    assert anon.get("/api/health").status_code == 200
    assert anon.get("/api/auth/config").json()["has_users"] is True


def test_register_login_me_logout(anon):
    r = anon.post("/api/auth/register", json={"email": "New@Example.com", "password": PASSWORD, "name": "New"})
    assert r.status_code == 201
    assert anon.post("/api/auth/register", json={"email": "new@example.com", "password": PASSWORD}).status_code == 409
    body = login(anon, "new@example.com")
    me = body["user"]
    assert me["email"] == "new@example.com" and me["roles"] == ["user"]
    assert "accounts.read" in me["permissions"] and "users.read" not in me["permissions"]
    assert me["plan"]["id"] == "free"
    assert anon.get("/api/auth/me").json()["id"] == me["id"]
    # verification mail was sent
    assert any(m.to == "new@example.com" for m in mailer.outbox)


def test_weak_password_rejected(anon):
    r = anon.post("/api/auth/register", json={"email": "weak@example.com", "password": "short"})
    assert r.status_code == 422 and r.json()["code"] == "weak_password"


def test_generic_error_and_lockout(anon):
    for _ in range(5):
        r = anon.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": "wrong-password!"})
        assert r.status_code == 401 and r.json()["detail"] == "Invalid e-mail or password"
    # unknown user: same message (no enumeration)
    assert anon.post("/api/auth/login", json={"email": "nobody@example.com", "password": "x" * 12}).json()[
        "detail"
    ] == ("Invalid e-mail or password")
    # locked even with the right password
    assert anon.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": PASSWORD}).status_code == 429


def test_cookie_refresh_rotation_and_reuse_detection(anon):
    r = anon.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": PASSWORD, "remember": True})
    assert "refresh_token" not in r.json()  # cookie transport: JS never sees it
    cookie = r.cookies.get("xm_refresh")
    assert cookie
    set_cookie = r.headers["set-cookie"].lower()
    assert "httponly" in set_cookie and "samesite=strict" in set_cookie and "path=/api/auth" in set_cookie

    assert anon.post("/api/auth/refresh").status_code == 400  # CSRF guard: custom header required
    r2 = anon.post("/api/auth/refresh", headers=WEB)
    assert r2.status_code == 200
    new_cookie = r2.cookies.get("xm_refresh")
    assert new_cookie and new_cookie != cookie
    old_access = r.json()["access_token"]
    assert anon.get("/api/auth/me", headers={"Authorization": f"Bearer {old_access}"}).status_code == 401


def test_body_refresh_reuse_revokes_session(anon):
    body = anon.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": PASSWORD, "transport": "body"}).json()
    first = body["refresh_token"]
    second = anon.post("/api/auth/refresh", json={"refresh_token": first}).json()["refresh_token"]
    # replay of the old token after the grace window = theft → session dies
    with get_engine().begin() as conn:
        conn.execute(text("update auth_session set rotated_at = '2000-01-01 00:00:00'"))
    assert anon.post("/api/auth/refresh", json={"refresh_token": first}).status_code == 401
    assert anon.post("/api/auth/refresh", json={"refresh_token": second}).status_code == 401


def test_logout_revokes(anon):
    body = login(anon, ADMIN_EMAIL, transport="body")
    assert anon.post("/api/auth/logout", json={"refresh_token": body["refresh_token"]}).status_code == 204
    assert anon.get("/api/auth/me").status_code == 401


def test_forgot_and_reset_password(anon):
    anon.post("/api/auth/register", json={"email": "forgot@example.com", "password": PASSWORD})
    mailer.outbox.clear()
    assert anon.post("/api/auth/password/forgot", json={"email": "forgot@example.com"}).status_code == 202
    # unknown e-mail: identical answer, no mail
    assert anon.post("/api/auth/password/forgot", json={"email": "ghost@example.com"}).status_code == 202
    assert [m.to for m in mailer.outbox] == ["forgot@example.com"]
    token = mailer.outbox[0].body.split("token=")[1].split()[0]

    session = login(anon, "forgot@example.com")
    new_pw = "brand-new-passphrase"
    assert anon.post("/api/auth/password/reset", json={"token": token, "password": new_pw}).status_code == 204
    assert anon.get("/api/auth/me", headers={"Authorization": f"Bearer {session['access_token']}"}).status_code == 401
    assert (
        anon.post("/api/auth/password/reset", json={"token": token, "password": new_pw}).status_code == 400
    )  # one-shot
    me = login(anon, "forgot@example.com", new_pw)["user"]
    assert me["email_verified"] is True


def test_change_password_keeps_current_session(make_user):
    c = make_user(["user"])
    other = TestClient(app)
    login(other, c.email)
    r = c.post("/api/auth/password/change", json={"current_password": "nope-nope-nope", "new_password": "x" * 12})
    assert r.status_code == 400
    r = c.post(
        "/api/auth/password/change", json={"current_password": PASSWORD, "new_password": "another-good-passphrase"}
    )
    assert r.status_code == 204
    assert c.get("/api/auth/me").status_code == 200
    assert other.get("/api/auth/me").status_code == 401


def test_registration_can_be_closed(client):
    client.put("/api/settings", json={"auth.registration": "closed"})
    r = client.post("/api/auth/register", json={"email": "late@example.com", "password": PASSWORD})
    assert r.status_code == 403
    client.put("/api/settings", json={"auth.registration": "open"})


def test_service_token(anon):
    token = "s" * 40
    settings = get_settings().model_copy(update={"api_token": SecretStr(token)})
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        assert anon.get("/api/users", headers={"Authorization": f"Bearer {token}"}).status_code == 200
        assert anon.get("/api/users", headers={"Authorization": "Bearer wrong"}).status_code == 401
    finally:
        app.dependency_overrides.clear()
