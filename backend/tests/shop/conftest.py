import os

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.modules.shop.db.models import Base, Category, DeliveryType, Product, User
from app.modules.shop.utils.crypto import init_cipher

init_cipher(Fernet.generate_key().decode())

# Đặt TEST_DATABASE_URL=postgresql+asyncpg://... để chạy test trên Postgres thật (gồm test đồng thời)
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:")
IS_POSTGRES = TEST_DATABASE_URL.startswith("postgresql")


@pytest.fixture
async def engine():
    eng = create_async_engine(TEST_DATABASE_URL)
    if not IS_POSTGRES:

        @event.listens_for(eng.sync_engine, "connect")
        def _fk_on(dbapi_conn, _):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await eng.dispose()


@pytest.fixture
def sessionmaker(engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
async def session(sessionmaker):
    async with sessionmaker() as s:
        yield s


async def make_user(session: AsyncSession, user_id: int = 100001, balance: int = 0, **kw) -> User:
    user = User(id=user_id, full_name=f"User {user_id}", balance=balance, **kw)
    session.add(user)
    await session.commit()
    return user


async def make_product(
    session: AsyncSession,
    price: int = 10_000,
    delivery_type: DeliveryType = DeliveryType.STOCK,
    stock: int = 0,
    **kw,
) -> Product:
    cat = Category(name="Cat")
    session.add(cat)
    await session.flush()
    product = Product(category_id=cat.id, name="Via VN", price=price, delivery_type=delivery_type, **kw)
    session.add(product)
    await session.flush()
    if stock:
        from app.modules.shop.db.repositories import CatalogRepo

        await CatalogRepo(session).add_stock(product.id, [f"acc{i}|pass{i}" for i in range(stock)])
    await session.commit()
    return product


@pytest.fixture
async def client(sessionmaker):
    from aiohttp.test_utils import TestClient, TestServer

    from app.modules.shop.web.server import create_app
    from tests.shop.test_web import FakeNotifier

    settings = _admin_settings()
    app = create_app(settings, sessionmaker, FakeNotifier(), {})
    async with TestClient(TestServer(app)) as c:
        c.settings = settings
        yield c


def _admin_settings():
    import tempfile

    from app.modules.shop.config import Settings

    return Settings(
        _env_file=None,
        bot_token="1:x",
        stock_encryption_key="k" * 44,
        admin_ids=[900],
        web_base_url="http://testserver",
        data_dir=tempfile.mkdtemp(prefix="bot-test-"),
    )


@pytest.fixture(autouse=True)
def _reset_blog_rate_limit():
    """Bộ đếm nhập sai mật khẩu blog là toàn cục (dùng chung route cũ và mới): mỗi test bắt đầu sạch."""
    from app.modules.shop import blog_pages

    blog_pages._attempts.clear()
