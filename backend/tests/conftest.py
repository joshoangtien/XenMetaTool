import os
import tempfile

# Isolate tests from the developer's DB and .env; must run before any `app` import.
os.environ.update(
    XENMETA_ENV="test",
    XENMETA_DATA_DIR=tempfile.mkdtemp(prefix="xenmeta-test-"),
    XENMETA_DATABASE_URL="",
    XENMETA_REDIS_URL="",
    XENMETA_API_TOKEN="",
    XENMETA_SECRET_KEY="",
    XENMETA_MAIL_BACKEND="memory",
    XENMETA_MAIL_POLLER="false",
    XENMETA_ALLOWED_HOSTS="testserver,127.0.0.1,localhost",
)

import time  # noqa: E402
import uuid  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import select  # noqa: E402

from app.db import session_scope  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.auth import service  # noqa: E402
from app.modules.auth.models import User  # noqa: E402
from app.services import mailer  # noqa: E402

PASSWORD = "correct-horse-battery"
ADMIN_EMAIL = "admin@example.com"


def login(c: TestClient, email: str, password: str = PASSWORD, **extra) -> dict:
    r = c.post("/api/auth/login", json={"email": email, "password": password, **extra})
    assert r.status_code == 200, r.text
    body = r.json()
    c.headers["Authorization"] = f"Bearer {body['access_token']}"
    return body


@pytest.fixture
def anon():
    """Unauthenticated client (lifespan runs: migrations, role seeding)."""
    mailer.outbox.clear()
    with TestClient(app) as c:
        with session_scope() as s:
            if not s.exec(select(User).where(User.email == ADMIN_EMAIL)).first():
                service.create_user(s, ADMIN_EMAIL, PASSWORD, "Admin", [service.ADMIN])
        yield c


@pytest.fixture
def client(anon):
    """Signed in as admin."""
    login(anon, ADMIN_EMAIL)
    return anon


@pytest.fixture
def make_user(anon):
    """make_user(roles) → TestClient signed in as a fresh user with those roles.
    Shares the app started by `anon` (no second lifespan, so the event bus/runner aren't restarted)."""

    def make(roles: list[str], plan: str = "free") -> TestClient:
        email = f"u{uuid.uuid4().hex[:8]}@example.com"
        with session_scope() as s:
            u = service.create_user(s, email, PASSWORD, "", roles)
            u.plan = plan
            s.add(u)
            s.commit()
        c = TestClient(app)
        login(c, email)
        c.email = email  # type: ignore[attr-defined]
        return c

    return make


def wait_for(fn, timeout=5.0, interval=0.02):
    """Poll `fn` until it returns a truthy value."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if result := fn():
            return result
        time.sleep(interval)
    raise AssertionError("condition not met in time")
