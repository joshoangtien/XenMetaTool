from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import AppSetting


async def get_setting(session: AsyncSession, key: str, default: dict[str, Any]) -> dict[str, Any]:
    row = await session.get(AppSetting, key)
    return {**default, **(row.value if row else {})}


async def set_setting(session: AsyncSession, key: str, value: dict[str, Any]) -> None:
    row = await session.get(AppSetting, key)
    if row is None:
        session.add(AppSetting(key=key, value=value))
    else:
        row.value = value
    await session.flush()
