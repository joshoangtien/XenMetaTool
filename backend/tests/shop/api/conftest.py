"""Test API shop trên FastAPI (app XenMeta thật, đăng nhập XenMeta, quyền shop.*).

`client` có cùng giao diện với TestClient aiohttp của test cũ (`resp.status`, `await resp.json()`, FormData…)
để các test web cũ chuyển sang gần như nguyên văn. API dùng chung database in-memory với fixture `session`.
"""

from __future__ import annotations

import os
import tempfile

import httpx
import pytest
from aiohttp import FormData
from sqlmodel import select

from app.db import session_scope
from app.main import app
from app.modules.auth import service
from app.modules.auth.models import User as XUser
from app.modules.shop import runtime
from app.modules.shop.config import Settings
from tests.conftest import ADMIN_EMAIL, PASSWORD
from tests.shop.conftest import FakeNotifier


class Resp:
    """httpx.Response với API kiểu aiohttp."""

    def __init__(self, r: httpx.Response) -> None:
        self._r = r
        self.status = r.status_code
        self.headers = r.headers
        self.cookies = r.cookies

    async def json(self):
        return self._r.json()

    async def text(self) -> str:
        return self._r.text

    async def read(self) -> bytes:
        return self._r.content


def _convert(kwargs: dict) -> dict:
    data = kwargs.get("data")
    if isinstance(data, FormData):  # aiohttp FormData -> httpx data + files
        fields, files = {}, []
        for opts, _headers, value in data._fields:
            name, filename = opts["name"], opts.get("filename")
            if filename is None:
                fields[name] = value
            else:
                files.append((name, (filename, value if isinstance(value, bytes) else value.encode())))
        kwargs["data"], kwargs["files"] = fields, files
    kwargs.pop("allow_redirects", None)
    return kwargs


class ApiClient:
    def __init__(self, http: httpx.AsyncClient, settings: Settings, notifier: FakeNotifier) -> None:
        self.http = http
        self.settings = settings
        self.notifier = notifier

    async def _call(self, method: str, url: str, **kw) -> Resp:
        follow = kw.get("allow_redirects", True)
        return Resp(await self.http.request(method, url, follow_redirects=follow, **_convert(kw)))

    async def get(self, url, **kw):
        return await self._call("GET", url, **kw)

    async def post(self, url, **kw):
        return await self._call("POST", url, **kw)

    async def put(self, url, **kw):
        return await self._call("PUT", url, **kw)

    async def patch(self, url, **kw):
        return await self._call("PATCH", url, **kw)

    async def delete(self, url, **kw):
        return await self._call("DELETE", url, **kw)

    def clear_cookies(self) -> None:
        self.http.cookies.clear()

    async def anon_get(self, url: str) -> Resp:
        """GET không kèm token đăng nhập (người ngoài)."""
        auth = self.http.headers.pop("Authorization", None)
        try:
            return await self.get(url)
        finally:
            if auth:
                self.http.headers["Authorization"] = auth


def _recording(asgi_app):
    """Đặt SHOP_API_TRACE=<file> để ghi lại các request đã gọi (đo độ phủ endpoint)."""
    out = os.environ.get("SHOP_API_TRACE")
    if not out:
        return asgi_app

    async def app_(scope, receive, send):
        if scope["type"] == "http":
            with open(out, "a", encoding="utf-8") as fh:  # noqa: ASYNC230 — chỉ khi đo độ phủ trong test
                fh.write(f"{scope['method']} {scope['path']}\n")
        await asgi_app(scope, receive, send)

    return app_


def shop_settings(**kw) -> Settings:
    base = dict(
        _env_file=None,
        bot_token="1:x",
        stock_encryption_key="k" * 44,
        admin_ids=[900],
        web_base_url="http://testserver",
        data_dir=tempfile.mkdtemp(prefix="shop-api-test-"),
    )
    return Settings(**{**base, **kw})


async def login_admin(http: httpx.AsyncClient) -> None:
    r = await http.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": PASSWORD})
    assert r.status_code == 200, r.text
    http.headers["Authorization"] = f"Bearer {r.json()['access_token']}"


@pytest.fixture
async def client(sessionmaker):
    notifier = FakeNotifier()
    settings = shop_settings()
    async with app.router.lifespan_context(app):  # migrate DB XenMeta, nạp quyền, startup các module
        with session_scope() as s:
            if not s.exec(select(XUser).where(XUser.email == ADMIN_EMAIL)).first():
                service.create_user(s, ADMIN_EMAIL, PASSWORD, "Admin", [service.ADMIN])
        rt = runtime.build(settings, notifier=notifier, init_crypto=False)  # khóa kho đã nạp ở tests/shop/conftest.py
        rt.sessionmaker = sessionmaker  # cùng database in-memory với fixture `session`
        previous = runtime._runtime
        runtime.install(rt)
        transport = httpx.ASGITransport(app=_recording(app))
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
            await login_admin(http)
            yield ApiClient(http, settings, notifier)
        await rt.engine.dispose()
        runtime.install(previous)


@pytest.fixture
def client_small(client, tmp_path):
    """Như client nhưng giới hạn upload 1MB (test file quá lớn) và lưu file vào tmp_path."""
    client.settings.max_upload_mb = 1
    client.settings.data_dir = str(tmp_path)
    return client
