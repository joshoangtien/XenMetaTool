"""Điểm danh hằng ngày: thưởng vào ví, tăng dần theo chuỗi ngày liên tiếp."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import CheckIn, Transaction, TransactionType
from app.modules.shop.db.repositories import UserRepo
from app.modules.shop.services import wallet
from app.modules.shop.services.errors import ServiceError, UserNotFound
from app.modules.shop.services.settings_store import get_setting, set_setting

KEY = "checkin"
DEFAULT = {"enabled": False, "base": 500, "step": 100, "max_streak": 7, "require_deposit": True}


class CheckInError(ServiceError):
    pass


async def get_config(session: AsyncSession) -> dict:
    return await get_setting(session, KEY, DEFAULT)


async def update_config(
    session: AsyncSession, *, enabled: bool, base: int, step: int, max_streak: int, require_deposit: bool
) -> dict:
    if base < 0 or step < 0:
        raise CheckInError("Tiền thưởng không được âm")
    if base + step * (max_streak - 1) > 1_000_000:
        raise CheckInError("Thưởng mỗi lần tối đa 1.000.000đ")
    if not 1 <= max_streak <= 365:
        raise CheckInError("Chuỗi tối đa phải từ 1 đến 365 ngày")
    cfg = {"enabled": enabled, "base": base, "step": step, "max_streak": max_streak, "require_deposit": require_deposit}
    await set_setting(session, KEY, cfg)
    await session.commit()
    return cfg


def reward_for(cfg: dict, streak: int) -> int:
    """Ngày 1 nhận `base`, mỗi ngày liên tiếp +`step`, tối đa ở ngày `max_streak`."""
    return int(cfg["base"]) + int(cfg["step"]) * (min(streak, int(cfg["max_streak"])) - 1)


def today(tz: ZoneInfo) -> date:
    return datetime.now(tz).date()


async def _last(session: AsyncSession, user_id: int) -> CheckIn | None:
    stmt = select(CheckIn).where(CheckIn.user_id == user_id).order_by(CheckIn.day.desc()).limit(1)
    return (await session.execute(stmt)).scalar_one_or_none()


@dataclass
class CheckInStatus:
    checked_today: bool
    streak: int  # chuỗi hiện tại (tính cả hôm nay nếu đã điểm danh)
    next_reward: int  # thưởng của lần điểm danh kế tiếp


async def status(session: AsyncSession, user_id: int, tz: ZoneInfo) -> CheckInStatus:
    cfg = await get_config(session)
    last = await _last(session, user_id)
    d = today(tz)
    if last is not None and last.day == d:
        return CheckInStatus(True, last.streak, reward_for(cfg, last.streak + 1))
    streak = last.streak if last is not None and last.day == d - timedelta(days=1) else 0
    return CheckInStatus(False, streak, reward_for(cfg, streak + 1))


@dataclass
class CheckInResult:
    amount: int
    streak: int
    balance: int
    next_reward: int


async def _has_deposit(session: AsyncSession, user_id: int) -> bool:
    stmt = select(Transaction.id).where(Transaction.user_id == user_id, Transaction.type == TransactionType.TOPUP)
    return (await session.execute(stmt.limit(1))).first() is not None


async def check_in(session: AsyncSession, user_id: int, tz: ZoneInfo) -> CheckInResult:
    cfg = await get_config(session)
    if not cfg["enabled"]:
        raise CheckInError("Điểm danh đang tạm tắt")
    try:
        # Khóa user để các lần bấm dồn dập xếp hàng; unique (user, ngày) là chốt chặn cuối
        if await UserRepo(session).get(user_id, for_update=True) is None:
            raise UserNotFound(f"User {user_id} không tồn tại")
        if cfg["require_deposit"] and not await _has_deposit(session, user_id):
            raise CheckInError("Điểm danh dành cho tài khoản đã từng nạp tiền. Nạp lần đầu để mở khóa nhé!")
        d = today(tz)
        last = await _last(session, user_id)
        if last is not None and last.day == d:
            raise CheckInError("Hôm nay bạn đã điểm danh rồi, quay lại vào ngày mai nhé!")
        streak = last.streak + 1 if last is not None and last.day == d - timedelta(days=1) else 1
        amount = reward_for(cfg, streak)
        session.add(CheckIn(user_id=user_id, day=d, streak=streak, amount=amount))
        await session.flush()
        balance = (await UserRepo(session).get(user_id)).balance
        if amount > 0:
            tx = await wallet.change_balance(
                session, user_id, amount, TransactionType.CHECKIN, note=f"Điểm danh ngày {streak}"
            )
            balance = tx.balance_after
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise CheckInError("Hôm nay bạn đã điểm danh rồi, quay lại vào ngày mai nhé!") from exc
    except Exception:
        await session.rollback()
        raise
    return CheckInResult(amount, streak, balance, reward_for(cfg, streak + 1))


async def stats(session: AsyncSession, tz: ZoneInfo) -> dict:
    d = today(tz)
    week_ago = d - timedelta(days=6)
    today_count = (await session.execute(select(func.count(CheckIn.id)).where(CheckIn.day == d))).scalar_one()
    week = await session.execute(
        select(
            func.count(CheckIn.id),
            func.coalesce(func.sum(CheckIn.amount), 0),
            func.count(func.distinct(CheckIn.user_id)),
        ).where(CheckIn.day >= week_ago)
    )
    count, paid, users = week.one()
    best = await session.execute(
        select(CheckIn.user_id, CheckIn.streak).where(CheckIn.day == d).order_by(CheckIn.streak.desc()).limit(10)
    )
    return {
        "today": int(today_count),
        "week_checkins": int(count),
        "week_paid": int(paid),
        "week_users": int(users),
        "top_streaks_today": [{"user_id": uid, "streak": s} for uid, s in best.all()],
    }
