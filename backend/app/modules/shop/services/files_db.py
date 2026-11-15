from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import Product


async def remember_file_id(session: AsyncSession, product: Product | None, file_id: str | None) -> None:
    """Lưu file_id Telegram sau lần upload đầu để các lần sau gửi lại tức thì."""
    if product is None or not file_id or product.file_tg_id == file_id:
        return
    await session.execute(update(Product).where(Product.id == product.id).values(file_tg_id=file_id))
    await session.commit()
