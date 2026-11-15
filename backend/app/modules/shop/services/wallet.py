from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import Transaction, TransactionType
from app.modules.shop.db.repositories import UserRepo
from app.modules.shop.services.errors import InsufficientBalance, UserNotFound


async def change_balance(
    session: AsyncSession,
    user_id: int,
    amount: int,
    tx_type: TransactionType,
    *,
    ref: str | None = None,
    note: str | None = None,
    allow_negative: bool = False,
) -> Transaction:
    """Cộng/trừ số dư và ghi sổ cái. KHÔNG commit — caller quyết định transaction."""
    user = await UserRepo(session).get(user_id, for_update=True)
    if user is None:
        raise UserNotFound(f"User {user_id} không tồn tại")

    new_balance = user.balance + amount
    if new_balance < 0 and not allow_negative:
        raise InsufficientBalance(balance=user.balance, required=-amount)

    user.balance = new_balance
    tx = Transaction(
        user_id=user_id,
        amount=amount,
        balance_after=new_balance,
        type=tx_type,
        ref=ref,
        note=note[:256] if note else None,
    )
    session.add(tx)
    await session.flush()
    return tx


async def recent_transactions(session: AsyncSession, user_id: int, limit: int = 10) -> list[Transaction]:
    stmt = select(Transaction).where(Transaction.user_id == user_id).order_by(Transaction.id.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars())
