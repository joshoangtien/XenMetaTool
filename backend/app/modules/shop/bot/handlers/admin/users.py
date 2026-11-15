from datetime import UTC, datetime, timedelta

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.bot.callbacks import AdminCB
from app.modules.shop.bot.keyboards import admin as kb
from app.modules.shop.bot.notify import notify_credit
from app.modules.shop.config import Settings
from app.modules.shop.db.models import Coupon, TransactionType, User
from app.modules.shop.db.repositories import OrderRepo, UserRepo
from app.modules.shop.services import coupon as coupon_service
from app.modules.shop.services import wallet
from app.modules.shop.services.errors import ServiceError
from app.modules.shop.services.notification import Notifier
from app.modules.shop.services.payment.processing import assign_payment, list_unmatched
from app.modules.shop.utils.formatting import esc, money, parse_amount

router = Router(name="admin.users")


async def _find_user(session: AsyncSession, raw: str) -> User | None:
    raw = raw.strip()
    repo = UserRepo(session)
    if raw.lstrip("-").isdigit():
        return await repo.get(int(raw))
    return await repo.get_by_username(raw)


@router.message(Command("user"))
async def cmd_user(message: Message, command: CommandObject, session: AsyncSession) -> None:
    if not command.args:
        await message.answer("Cú pháp: /user &lt;id|@username&gt;")
        return
    user = await _find_user(session, command.args)
    if user is None:
        await message.answer("Không tìm thấy user")
        return
    orders = await OrderRepo(session).count_by_user(user.id)
    txs = await wallet.recent_transactions(session, user.id, limit=10)
    text = (
        f"👤 <b>{esc(user.full_name)}</b> @{esc(user.username or '-')}\n"
        f"ID: <code>{user.id}</code>\n"
        f"Số dư: <b>{money(user.balance)}</b>\n"
        f"Đơn hàng: {orders}\n"
        f"Người giới thiệu: {user.referrer_id or '-'}\n"
        f"Trạng thái: {'⛔️ Bị khóa' if user.is_banned else '✅ Hoạt động'}\n"
        f"Tham gia: {user.created_at.strftime('%d/%m/%Y')}\n"
    )
    if txs:
        text += "\n<b>Giao dịch gần đây</b>\n" + "".join(
            f"• {t.created_at.strftime('%d/%m %H:%M')} {texts.TX_TYPES.get(t.type.value, t.type.value)} "
            f"{'+' if t.amount > 0 else ''}{money(t.amount)} → {money(t.balance_after)}\n"
            for t in txs
        )
    await message.answer(text)


@router.message(Command("addbal"))
async def cmd_addbal(message: Message, command: CommandObject, session: AsyncSession, notifier: Notifier) -> None:
    parts = (command.args or "").split(maxsplit=2)
    amount = parse_amount(parts[1].lstrip("-")) if len(parts) >= 2 else None
    if len(parts) < 2 or amount is None:
        await message.answer("Cú pháp: /addbal &lt;id&gt; &lt;số tiền&gt; [ghi chú]  (số âm để trừ)")
        return
    if parts[1].startswith("-"):
        amount = -amount
    user = await _find_user(session, parts[0])
    if user is None:
        await message.answer("Không tìm thấy user")
        return
    note = parts[2] if len(parts) > 2 else f"Admin {message.from_user.id}"
    try:
        tx = await wallet.change_balance(
            session, user.id, amount, TransactionType.ADMIN_ADJUST, ref=f"admin:{message.from_user.id}", note=note
        )
        await session.commit()
    except ServiceError as exc:
        await session.rollback()
        await message.answer(f"❌ {esc(exc)}")
        return
    await message.answer(
        f"✅ {'+' if amount > 0 else ''}{money(amount)} cho <code>{user.id}</code>. Số dư: {money(tx.balance_after)}"
    )
    await notifier.to_user(
        user.id,
        f"💰 Số dư của bạn được điều chỉnh {'+' if amount > 0 else ''}{money(amount)}.\n"
        f"Số dư mới: <b>{money(tx.balance_after)}</b>",
    )


async def _set_ban(
    message: Message, command: CommandObject, session: AsyncSession, settings: Settings, banned: bool
) -> None:
    if not command.args:
        await message.answer(f"Cú pháp: /{'ban' if banned else 'unban'} &lt;id|@username&gt;")
        return
    user = await _find_user(session, command.args)
    if user is None:
        await message.answer("Không tìm thấy user")
        return
    if banned and user.id in settings.admin_ids:
        await message.answer("Không thể khóa admin.")
        return
    user.is_banned = banned
    await session.commit()
    await message.answer(f"✅ Đã {'khóa' if banned else 'mở khóa'} <code>{user.id}</code>.")


@router.message(Command("ban"))
async def cmd_ban(message: Message, command: CommandObject, session: AsyncSession, settings: Settings) -> None:
    await _set_ban(message, command, session, settings, True)


@router.message(Command("unban"))
async def cmd_unban(message: Message, command: CommandObject, session: AsyncSession, settings: Settings) -> None:
    await _set_ban(message, command, session, settings, False)


# ---------- Nạp tiền chưa khớp ----------


@router.callback_query(AdminCB.filter(F.section == "unmatched"))
async def unmatched(callback: CallbackQuery, session: AsyncSession) -> None:
    payments = await list_unmatched(session)
    if not payments:
        text = "Không có giao dịch nạp nào chưa khớp."
    else:
        text = "💸 <b>Giao dịch chưa khớp</b> (dùng /assign &lt;id&gt; &lt;user_id&gt;)\n\n" + "".join(
            f"#{p.id} | {money(p.amount)} | {p.created_at.strftime('%d/%m %H:%M')}\n<i>{esc(p.content[:100])}</i>\n\n"
            for p in payments
        )
    await callback.message.edit_text(text, reply_markup=kb.back_to_menu())
    await callback.answer()


@router.message(Command("assign"))
async def cmd_assign(
    message: Message, command: CommandObject, session: AsyncSession, settings: Settings, notifier: Notifier
) -> None:
    parts = (command.args or "").split()
    if len(parts) != 2 or not parts[0].isdigit():
        await message.answer("Cú pháp: /assign &lt;payment_id&gt; &lt;user_id|@username&gt;")
        return
    user = await _find_user(session, parts[1])
    if user is None:
        await message.answer("Không tìm thấy user")
        return
    try:
        result = await assign_payment(session, int(parts[0]), user.id, referral_percent=settings.referral_percent)
    except ServiceError as exc:
        await message.answer(f"❌ {esc(exc)}")
        return
    await notify_credit(notifier, result)
    await message.answer(f"✅ Đã cộng {money(result.payment.amount)} cho <code>{user.id}</code>.")


# ---------- Mã giảm giá ----------


@router.message(Command("coupon"))
async def cmd_coupon(message: Message, command: CommandObject, session: AsyncSession) -> None:
    parts = (command.args or "").split()
    try:
        code, percent = parts[0], int(parts[1])
        max_uses = int(parts[2]) if len(parts) > 2 and parts[2] != "0" else None
        days = int(parts[3]) if len(parts) > 3 else None
    except (IndexError, ValueError):
        await message.answer(
            "Cú pháp: /coupon &lt;MÃ&gt; &lt;%&gt; [số lượt, 0=∞] [số ngày]\nVD: /coupon SALE10 10 100 7"
        )
        return
    expires = datetime.now(UTC) + timedelta(days=days) if days else None
    if (await session.execute(select(Coupon.id).where(Coupon.code == code.upper()))).first():
        await message.answer("Mã đã tồn tại.")
        return
    try:
        coupon = await coupon_service.create_coupon(session, code, percent, max_uses, expires)
        await session.commit()
    except ServiceError as exc:
        await session.rollback()
        await message.answer(f"❌ {esc(exc)}")
        return
    await message.answer(
        f"✅ Tạo mã <code>{coupon.code}</code> giảm {coupon.percent}%"
        + (f", {coupon.max_uses} lượt" if coupon.max_uses else "")
        + (f", hết hạn {expires.strftime('%d/%m/%Y %H:%M')} UTC" if expires else "")
    )


@router.message(Command("coupons"))
async def cmd_coupons(message: Message, session: AsyncSession) -> None:
    coupons = list(
        (
            await session.execute(select(Coupon).where(Coupon.is_active.is_(True)).order_by(Coupon.id.desc()).limit(30))
        ).scalars()
    )
    if not coupons:
        await message.answer("Chưa có mã giảm giá nào đang bật.")
        return
    lines = [
        f"<code>{c.code}</code> −{c.percent}% | {c.used_count}/{c.max_uses or '∞'}"
        + (f" | HSD {c.expires_at.strftime('%d/%m/%Y')}" if c.expires_at else "")
        for c in coupons
    ]
    await message.answer("🎟 <b>Mã giảm giá</b>\n\n" + "\n".join(lines))


@router.message(Command("delcoupon"))
async def cmd_delcoupon(message: Message, command: CommandObject, session: AsyncSession) -> None:
    code = (command.args or "").strip().upper()
    coupon = (await session.execute(select(Coupon).where(Coupon.code == code))).scalar_one_or_none() if code else None
    if coupon is None:
        await message.answer("Không tìm thấy mã.")
        return
    coupon.is_active = False
    await session.commit()
    await message.answer(f"✅ Đã tắt mã <code>{coupon.code}</code>.")
