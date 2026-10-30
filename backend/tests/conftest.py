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
    XENMETA_ALLOWED_HOSTS="testserver,127.0.0.1,localhost",
)

import time  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def wait_for(fn, timeout=5.0, interval=0.02):
    """Poll `fn` until it returns a truthy value."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if result := fn():
            return result
        time.sleep(interval)
    raise AssertionError("condition not met in time")
