"""Tạo dữ liệu mẫu để thử bot: python -m app.scripts.seed"""

import asyncio

from app.modules.shop.config import get_settings
from app.modules.shop.db.models import Category, DeliveryType, Product
from app.modules.shop.db.repositories import CatalogRepo
from app.modules.shop.db.session import create_engine, create_sessionmaker
from app.modules.shop.utils.crypto import init_cipher

DEMO = [
    (
        "Facebook",
        [("Via Việt cổ 2FA", 25_000, DeliveryType.STOCK, 20), ("Clone reg mới", 3_000, DeliveryType.STOCK, 50)],
    ),
    ("Gmail", [("Gmail new US", 4_000, DeliveryType.STOCK, 30)]),
    ("Dịch vụ", [("Tăng 1000 follow TikTok", 50_000, DeliveryType.MANUAL, 0)]),
]


async def main() -> None:
    settings = get_settings()
    init_cipher(settings.stock_encryption_key.get_secret_value())
    engine = create_engine(settings.database_url)
    sessionmaker = create_sessionmaker(engine)
    async with sessionmaker() as session:
        repo = CatalogRepo(session)
        for sort, (cat_name, products) in enumerate(DEMO):
            cat = Category(name=cat_name, sort_order=sort)
            session.add(cat)
            await session.flush()
            for name, price, delivery, stock in products:
                product = Product(category_id=cat.id, name=name, price=price, delivery_type=delivery)
                session.add(product)
                await session.flush()
                if stock:
                    await repo.add_stock(product.id, [f"{name.split()[0].lower()}{i}|pass{i}" for i in range(stock)])
        await session.commit()
    await engine.dispose()
    print("Đã tạo dữ liệu mẫu.")


if __name__ == "__main__":
    asyncio.run(main())
