from datetime import UTC, datetime, timedelta

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot import texts
from app.modules.shop.bot.callbacks import AdminCB
from app.modules.shop.bot.keyboards import admin as kb
from app.modules.shop.bot.states import AdminEmoji
from app.modules.shop.config import Settings
from app.modules.shop.db.models import Payment, PaymentStatus, User
from app.modules.shop.db.repositories import OrderRepo, UserRepo
from app.modules.shop.utils.formatting import money
from app.modules.shop.web.auth import make_login_link

router = Router(name="admin.panel")

MENU_TEXT = "🛠 <b>Bảng quản trị</b>"
HELP_TEXT = (
    "❓ <b>Lệnh admin</b>\n\n"
    "/admin — mở bảng quản trị\n"
    "/web — lấy link đăng nhập trang quản trị web\n"
    "/emoji — lấy ID custom emoji (logo) làm icon nút\n"
    "/user &lt;id|@username&gt; — xem thông tin user\n"
    "/addbal &lt;id&gt; &lt;số tiền&gt; [ghi chú] — cộng/trừ số dư (số âm để trừ)\n"
    "/ban &lt;id&gt; · /unban &lt;id&gt;\n"
    "/assign &lt;payment_id&gt; &lt;user_id&gt; — gán giao dịch nạp chưa khớp\n"
    "/order &lt;mã đơn&gt; — xem đơn\n"
    "/refund &lt;mã đơn&gt; [lý do] — hủy đơn & hoàn tiền\n"
    "/coupon &lt;MÃ&gt; &lt;%&gt; [số lượt] [số ngày] — tạo mã giảm giá\n"
    "/coupons — danh sách mã giảm giá\n"
    "/delcoupon &lt;MÃ&gt; — tắt mã giảm giá"
)


@router.message(Command("admin"))
@router.message(F.text == texts.BTN_ADMIN)
async def admin_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(MENU_TEXT, reply_markup=kb.menu())


@router.callback_query(AdminCB.filter(F.section == "menu"))
async def admin_menu_cb(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(MENU_TEXT, reply_markup=kb.menu())
    await callback.answer()


@router.callback_query(AdminCB.filter(F.section == "help"))
async def admin_help(callback: CallbackQuery) -> None:
    await callback.message.edit_text(HELP_TEXT, reply_markup=kb.back_to_menu())
    await callback.answer()


async def build_stats(session: AsyncSession) -> str:
    orders = OrderRepo(session)
    now = datetime.now(UTC)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    d_cnt, d_sum = await orders.revenue_since(today_start)
    w_cnt, w_sum = await orders.revenue_since(now - timedelta(days=7))
    a_cnt, a_sum = await orders.revenue_since(None)
    users = await UserRepo(session).count()
    new_today = (await session.execute(select(func.count(User.id)).where(User.created_at >= today_start))).scalar_one()
    total_balance = (await session.execute(select(func.coalesce(func.sum(User.balance), 0)))).scalar_one()
    topup_today = (
        await session.execute(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.status == PaymentStatus.SUCCESS, Payment.paid_at >= today_start
            )
        )
    ).scalar_one()
    pending = len(await orders.list_pending(limit=1000))
    return (
        "📊 <b>Thống kê</b> (giờ UTC)\n\n"
        f"👥 User: <b>{users}</b> (+{new_today} hôm nay)\n"
        f"💰 Tổng số dư user đang giữ: {money(int(total_balance))}\n"
        f"💸 Nạp hôm nay: {money(int(topup_today))}\n\n"
        f"🛒 Hôm nay: {d_cnt} đơn — <b>{money(d_sum)}</b>\n"
        f"🛒 7 ngày: {w_cnt} đơn — <b>{money(w_sum)}</b>\n"
        f"🛒 Tất cả: {a_cnt} đơn — <b>{money(a_sum)}</b>\n\n"
        f"🕐 Đơn chờ giao: {pending}"
    )


@router.callback_query(AdminCB.filter(F.section == "stats"))
async def admin_stats(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.message.edit_text(await build_stats(session), reply_markup=kb.back_to_menu())
    await callback.answer()


@router.message(Command("stats"))
async def admin_stats_cmd(message: Message, session: AsyncSession) -> None:
    await message.answer(await build_stats(session))


@router.message(Command("web"))
async def web_login(message: Message, settings: Settings) -> None:
    link = make_login_link(settings, message.from_user.id)
    await message.answer(
        "🌐 <b>Đăng nhập trang quản trị web</b>\n\n"
        f'<a href="{link}">👉 Bấm vào đây để đăng nhập</a>\n\n'
        "Link dùng <b>một lần</b>, hết hạn sau 10 phút. Không chia sẻ cho ai.",
        disable_web_page_preview=True,
    )


def _custom_emoji_ids(message: Message) -> list[str]:
    entities = list(message.entities or []) + list(message.caption_entities or [])
    ids = [e.custom_emoji_id for e in entities if e.type == "custom_emoji" and e.custom_emoji_id]
    if message.sticker and message.sticker.custom_emoji_id:
        ids.append(message.sticker.custom_emoji_id)
    return list(dict.fromkeys(ids))


async def _reply_emoji_ids(message: Message, ids: list[str]) -> None:
    lines = "\n".join(f"{i}. <code>{eid}</code>" for i, eid in enumerate(ids, 1))
    await message.answer(
        f"🔣 <b>ID custom emoji</b> (bấm để copy):\n\n{lines}\n\n"
        "Dán ID vào ô <b>Icon</b> của danh mục/sản phẩm trên trang quản trị web."
    )


@router.message(Command("emoji"))
async def emoji_start(message: Message, state: FSMContext) -> None:
    ids = _custom_emoji_ids(message)
    if ids:
        await _reply_emoji_ids(message, ids)
        return
    await state.set_state(AdminEmoji.waiting)
    await message.answer(
        "🔣 Gửi cho bot 1 tin nhắn chứa các <b>custom emoji</b> (logo) muốn dùng làm icon nút — "
        "bot sẽ trả lại ID của từng cái.\n\n"
        "<i>Logo chỉ hiện trên nút khi tài khoản chủ bot có Telegram Premium (hoặc bot có username Fragment).</i>",
        reply_markup=kb.cancel(),
    )


@router.message(AdminEmoji.waiting)
async def emoji_collect(message: Message, state: FSMContext) -> None:
    ids = _custom_emoji_ids(message)
    if not ids:
        await message.answer(
            "Không thấy custom emoji nào. Gửi emoji logo (custom emoji), không phải emoji thường.",
            reply_markup=kb.cancel(),
        )
        return
    await state.clear()
    await _reply_emoji_ids(message, ids)
