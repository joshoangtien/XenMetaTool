"""Mini game: Vòng quay may mắn."""

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import GamePrize, GameSpin, TransactionType
from app.modules.shop.db.repositories import UserRepo
from app.modules.shop.services import wallet
from app.modules.shop.services.errors import ServiceError, UserNotFound
from app.modules.shop.services.settings_store import get_setting, set_setting

SETTING_KEY = "lucky_wheel"
DEFAULT_CONFIG = {"enabled": False, "spins_per_day": 1, "cost": 0}
_rng = secrets.SystemRandom()


class GameError(ServiceError):
    pass


@dataclass
class SpinResult:
    prize_label: str
    amount: int
    cost: int
    balance_after: int
    spins_left: int


async def get_config(session: AsyncSession) -> dict:
    return await get_setting(session, SETTING_KEY, DEFAULT_CONFIG)


async def update_config(session: AsyncSession, *, enabled: bool, spins_per_day: int, cost: int) -> dict:
    if not 1 <= spins_per_day <= 100:
        raise GameError("Số lượt mỗi ngày phải từ 1 đến 100")
    if cost < 0:
        raise GameError("Giá mỗi lượt không được âm")
    config = {"enabled": enabled, "spins_per_day": spins_per_day, "cost": cost}
    await set_setting(session, SETTING_KEY, config)
    await session.commit()
    return config


async def list_prizes(session: AsyncSession, *, active_only: bool = False) -> list[GamePrize]:
    stmt = select(GamePrize).order_by(GamePrize.amount.desc(), GamePrize.id)
    if active_only:
        stmt = stmt.where(GamePrize.is_active.is_(True), GamePrize.weight > 0)
    return list((await session.execute(stmt)).scalars())


def _day_start(tz: ZoneInfo) -> datetime:
    """0h hôm nay theo giờ địa phương, đổi ra UTC (so sánh đúng trên mọi DB)."""
    return datetime.combine(datetime.now(tz).date(), time.min, tzinfo=tz).astimezone(UTC)


async def spins_today(session: AsyncSession, user_id: int, tz: ZoneInfo) -> int:
    stmt = select(func.count(GameSpin.id)).where(GameSpin.user_id == user_id, GameSpin.created_at >= _day_start(tz))
    return (await session.execute(stmt)).scalar_one()


async def spin(session: AsyncSession, user_id: int, tz: ZoneInfo) -> SpinResult:
    try:
        config = await get_config(session)
        if not config["enabled"]:
            raise GameError("Mini game đang tạm đóng")
        prizes = await list_prizes(session, active_only=True)
        if not prizes:
            raise GameError("Chưa có giải thưởng nào")

        # Khóa user trước khi đếm lượt để bấm liên tục cũng không vượt giới hạn
        user = await UserRepo(session).get(user_id, for_update=True)
        if user is None:
            raise UserNotFound(f"User {user_id} không tồn tại")
        used = await spins_today(session, user_id, tz)
        if used >= config["spins_per_day"]:
            raise GameError("Bạn đã hết lượt quay hôm nay, quay lại vào ngày mai nhé!")

        cost = int(config["cost"])
        balance = user.balance
        if cost > 0:
            tx = await wallet.change_balance(session, user_id, -cost, TransactionType.GAME_COST, note="Vòng quay")
            balance = tx.balance_after

        prize = _rng.choices(prizes, weights=[p.weight for p in prizes], k=1)[0]
        session.add(
            GameSpin(user_id=user_id, prize_id=prize.id, prize_label=prize.label, cost=cost, amount=prize.amount)
        )
        await session.flush()
        if prize.amount > 0:
            tx = await wallet.change_balance(
                session, user_id, prize.amount, TransactionType.GAME_PRIZE, note=f"Vòng quay: {prize.label}"
            )
            balance = tx.balance_after
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return SpinResult(prize.label, prize.amount, cost, balance, config["spins_per_day"] - used - 1)
