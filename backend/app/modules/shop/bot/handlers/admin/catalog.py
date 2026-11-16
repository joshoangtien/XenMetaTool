import asyncio

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.bot.callbacks import AdminCB
from app.modules.shop.bot.keyboards import admin as kb
from app.modules.shop.bot.states import AdminCategory, AdminProduct, AdminStock
from app.modules.shop.db.models import Category, DeliveryType, Product
from app.modules.shop.db.repositories import CatalogRepo
from app.modules.shop.services import stock_files
from app.modules.shop.utils.formatting import esc, money, parse_amount

router = Router(name="admin.catalog")

MAX_STOCK_FILE = 5 * 1024 * 1024
MAX_STOCK_ZIP = 20 * 1024 * 1024  # Bot API chỉ cho bot tải file tối đa 20MB
DELIVERY_LABELS = {
    DeliveryType.STOCK: "Tự động (kho)",
    DeliveryType.MANUAL: "Giao tay",
    DeliveryType.DIGITAL: "Nội dung cố định (tool/TUT)",
    DeliveryType.LICENSE: "Key XenMetaTool",
}


# ---------- Render helpers ----------


async def _render_categories(session: AsyncSession):
    cats = await CatalogRepo(session).list_categories(active_only=False)
    return "📂 <b>Danh mục</b>", kb.categories(cats)


async def _render_category(session: AsyncSession, cat: Category):
    repo = CatalogRepo(session)
    products = await repo.list_products(cat.id, active_only=False)
    stock = await repo.stock_counts([p.id for p in products])
    text = f"📂 <b>{esc(cat.name)}</b> {'(đang ẩn)' if not cat.is_active else ''}\nSản phẩm: {len(products)}"
    return text, kb.category(cat, products, stock)


async def _render_product(session: AsyncSession, p: Product):
    stock = await CatalogRepo(session).stock_count(p.id)
    text = (
        f"📦 <b>{esc(p.name)}</b> {'(đang ẩn)' if not p.is_active else ''}\n\n"
        f"Danh mục: {esc(p.category.name) if p.category else '<i>(không danh mục)</i>'}\n"
        f"Ghim lên đầu: {'có 📌' if p.is_pinned else 'không'}\n"
        f"Giá: <b>{money(p.price)}</b>\n"
        f"Kiểu giao: {DELIVERY_LABELS[p.delivery_type]}\n"
        f"Tồn kho: <b>{stock}</b>\n"
        f"Mua từ {p.min_qty} đến {p.max_qty}\n\n"
        f"Mô tả:\n{esc(p.description) or '<i>(trống)</i>'}"
    )
    return text, kb.product(p)


async def _render_uncategorized(session: AsyncSession):
    repo = CatalogRepo(session)
    products = await repo.list_products(None, active_only=False)
    stock = await repo.stock_counts([p.id for p in products])
    text = f"📦 <b>Sản phẩm không danh mục</b>\nSố lượng: {len(products)}\n<i>Hiện thẳng ở màn hình Mua hàng.</i>"
    return text, kb.uncategorized(products, stock)


# ---------- Categories ----------


@router.callback_query(AdminCB.filter(F.section == "cats"))
async def list_categories(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    await state.clear()
    text, markup = await _render_categories(session)
    await callback.message.edit_text(text, reply_markup=markup)
    await callback.answer()


@router.callback_query(AdminCB.filter(F.section == "uncat"))
async def list_uncategorized(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    await state.clear()
    text, markup = await _render_uncategorized(session)
    await callback.message.edit_text(text, reply_markup=markup)
    await callback.answer()


@router.callback_query(AdminCB.filter((F.section == "cat") & (F.action == "add")))
async def add_category(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminCategory.name)
    await callback.message.answer("Nhập tên danh mục mới:", reply_markup=kb.cancel())
    await callback.answer()


@router.message(AdminCategory.name, F.text)
async def add_category_name(message: Message, state: FSMContext, session: AsyncSession) -> None:
    session.add(Category(name=message.text.strip()[:128]))
    await session.commit()
    await state.clear()
    text, markup = await _render_categories(session)
    await message.answer("✅ Đã thêm danh mục.\n\n" + text, reply_markup=markup)


@router.callback_query(AdminCB.filter(F.section == "cat"))
async def category_action(
    callback: CallbackQuery, callback_data: AdminCB, state: FSMContext, session: AsyncSession
) -> None:
    await state.clear()
    cat = await CatalogRepo(session).get_category(callback_data.id)
    if cat is None:
        await callback.answer("Không tìm thấy danh mục", show_alert=True)
        return

    action = callback_data.action
    if action == "toggle":
        cat.is_active = not cat.is_active
        await session.commit()
    elif action == "rename":
        await state.set_state(AdminCategory.rename)
        await state.set_data({"category_id": cat.id})
        await callback.message.answer(f"Nhập tên mới cho <b>{esc(cat.name)}</b>:", reply_markup=kb.cancel())
        await callback.answer()
        return
    elif action == "delete":
        await callback.message.edit_text(
            f"🗑 Xóa danh mục <b>{esc(cat.name)}</b>?\n"
            "Sản phẩm bên trong <b>không bị xóa</b>, sẽ chuyển sang mục <i>Không danh mục</i>.",
            reply_markup=kb.confirm("cat", cat.id, "delete_yes", "cat", cat.id),
        )
        await callback.answer()
        return
    elif action == "delete_yes":
        await session.delete(cat)
        await session.commit()
        text, markup = await _render_categories(session)
        await callback.message.edit_text("✅ Đã xóa.\n\n" + text, reply_markup=markup)
        await callback.answer()
        return
    elif action == "addprod":
        await state.set_state(AdminProduct.name)
        await state.set_data({"category_id": cat.id})
        await callback.message.answer("Nhập <b>tên</b> sản phẩm:", reply_markup=kb.cancel())
        await callback.answer()
        return

    text, markup = await _render_category(session, cat)
    await callback.message.edit_text(text, reply_markup=markup)
    await callback.answer()


@router.message(AdminCategory.rename, F.text)
async def rename_category(message: Message, state: FSMContext, session: AsyncSession) -> None:
    data = await state.get_data()
    await state.clear()
    cat = await CatalogRepo(session).get_category(data["category_id"])
    if cat is None:
        await message.answer("Không tìm thấy danh mục")
        return
    cat.name = message.text.strip()[:128]
    await session.commit()
    text, markup = await _render_category(session, cat)
    await message.answer("✅ Đã đổi tên.\n\n" + text, reply_markup=markup)


# ---------- Thêm sản phẩm (wizard) ----------


@router.message(AdminProduct.name, F.text)
async def new_product_name(message: Message, state: FSMContext) -> None:
    await state.update_data(name=message.text.strip()[:256])
    await state.set_state(AdminProduct.price)
    await message.answer("Nhập <b>giá</b> (vd: 15000, 15k):", reply_markup=kb.cancel())


@router.message(AdminProduct.price, F.text)
async def new_product_price(message: Message, state: FSMContext) -> None:
    price = parse_amount(message.text)
    if price is None:
        await message.answer("Giá không hợp lệ, nhập lại:", reply_markup=kb.cancel())
        return
    await state.update_data(price=price)
    await state.set_state(AdminProduct.description)
    await message.answer("Nhập <b>mô tả</b> (gửi <code>-</code> để bỏ trống):", reply_markup=kb.cancel())


@router.message(AdminProduct.description, F.text)
async def new_product_desc(message: Message, state: FSMContext, session: AsyncSession) -> None:
    data = await state.get_data()
    await state.clear()
    desc = "" if message.text.strip() == "-" else message.text.strip()
    product = Product(category_id=data["category_id"], name=data["name"], price=data["price"], description=desc)
    session.add(product)
    await session.commit()
    product = await CatalogRepo(session).get_product(product.id)
    text, markup = await _render_product(session, product)
    await message.answer(
        "✅ Đã tạo sản phẩm. Bấm <b>Nhập hàng</b> để thêm hàng vào kho.\n\n" + text, reply_markup=markup
    )


# ---------- Sửa sản phẩm ----------

EDIT_PROMPTS = {
    "edit_name": "Nhập tên mới:",
    "edit_price": "Nhập giá mới:",
    "edit_desc": "Nhập mô tả mới (gửi <code>-</code> để xóa):",
    "edit_min": "Nhập số lượng tối thiểu mỗi đơn:",
    "edit_max": "Nhập số lượng tối đa mỗi đơn:",
}


@router.callback_query(AdminCB.filter(F.section == "prod"))
async def product_action(
    callback: CallbackQuery, callback_data: AdminCB, state: FSMContext, session: AsyncSession
) -> None:
    await state.clear()
    repo = CatalogRepo(session)
    p = await repo.get_product(callback_data.id)
    if p is None:
        await callback.answer("Không tìm thấy sản phẩm", show_alert=True)
        return

    action = callback_data.action
    notice = ""
    if action in EDIT_PROMPTS:
        await state.set_state(AdminProduct.edit_value)
        await state.set_data({"product_id": p.id, "field": action})
        await callback.message.answer(EDIT_PROMPTS[action], reply_markup=kb.cancel())
        await callback.answer()
        return
    if action == "stock":
        await state.set_state(AdminStock.waiting_content)
        await state.set_data({"product_id": p.id, "added": 0})
        await callback.message.answer(
            f"📥 Nhập hàng cho <b>{esc(p.name)}</b>\n\n"
            "Gửi text (mỗi dòng 1 item), file <code>.txt</code>, hoặc file <code>.zip</code> "
            "(mỗi file trong zip = 1 item, vd cookie). Có thể gửi nhiều lần.\n"
            "Xong thì bấm Hủy hoặc /admin.",
            reply_markup=kb.cancel(),
        )
        await callback.answer()
        return
    if action == "toggle":
        p.is_active = not p.is_active
        await session.commit()
    elif action == "pin":
        p.is_pinned = not p.is_pinned
        await session.commit()
    elif action == "type":
        # Key XenMetaTool cần chọn gói/số ngày: chỉ đặt được trên web, ở đây vòng về Tự động (kho)
        order = [DeliveryType.STOCK, DeliveryType.MANUAL, DeliveryType.DIGITAL]
        idx = order.index(p.delivery_type) if p.delivery_type in order else -1
        p.delivery_type = order[(idx + 1) % len(order)]
        await session.commit()
        if p.delivery_type == DeliveryType.DIGITAL:
            notice = "ℹ️ Nội dung số: nhập nội dung giao / upload file trên trang quản trị web (/web).\n\n"
    elif action == "clear":
        await callback.message.edit_text(
            f"🧹 Xóa toàn bộ hàng <b>chưa bán</b> của <b>{esc(p.name)}</b>?",
            reply_markup=kb.confirm("prod", p.id, "clear_yes", "prod", p.id),
        )
        await callback.answer()
        return
    elif action == "clear_yes":
        removed = await repo.clear_available_stock(p.id)
        await session.commit()
        notice = f"✅ Đã xóa {removed} item.\n\n"
    elif action == "delete":
        await callback.message.edit_text(
            f"🗑 Xóa sản phẩm <b>{esc(p.name)}</b> và hàng tồn? (Đơn cũ vẫn giữ lịch sử)",
            reply_markup=kb.confirm("prod", p.id, "delete_yes", "prod", p.id),
        )
        await callback.answer()
        return
    elif action == "delete_yes":
        cat = p.category
        await session.delete(p)
        await session.commit()
        text, markup = await (_render_category(session, cat) if cat else _render_uncategorized(session))
        await callback.message.edit_text("✅ Đã xóa sản phẩm.\n\n" + text, reply_markup=markup)
        await callback.answer()
        return

    await session.refresh(p)
    text, markup = await _render_product(session, p)
    await callback.message.edit_text(notice + text, reply_markup=markup)
    await callback.answer()


@router.message(AdminProduct.edit_value, F.text)
async def product_edit_value(message: Message, state: FSMContext, session: AsyncSession) -> None:
    data = await state.get_data()
    p = await CatalogRepo(session).get_product(data["product_id"])
    if p is None:
        await state.clear()
        await message.answer("Không tìm thấy sản phẩm")
        return
    field, raw = data["field"], message.text.strip()

    if field == "edit_name":
        p.name = raw[:256]
    elif field == "edit_desc":
        p.description = "" if raw == "-" else raw
    elif field == "edit_price":
        price = parse_amount(raw)
        if price is None:
            await message.answer("Giá không hợp lệ, nhập lại:", reply_markup=kb.cancel())
            return
        p.price = price
    elif field in ("edit_min", "edit_max"):
        if not raw.isdigit() or int(raw) < 1:
            await message.answer("Nhập số nguyên ≥ 1:", reply_markup=kb.cancel())
            return
        value = int(raw)
        if field == "edit_min":
            if value > p.max_qty:
                await message.answer(f"Min phải ≤ max ({p.max_qty}). Nhập lại:", reply_markup=kb.cancel())
                return
            p.min_qty = value
        else:
            if value < p.min_qty:
                await message.answer(f"Max phải ≥ min ({p.min_qty}). Nhập lại:", reply_markup=kb.cancel())
                return
            p.max_qty = value

    await session.commit()
    await state.clear()
    text, markup = await _render_product(session, p)
    await message.answer("✅ Đã cập nhật.\n\n" + text, reply_markup=markup)


# ---------- Nhập hàng ----------


def _split_lines(raw: str) -> list[str]:
    return [line.strip() for line in raw.replace("\r\n", "\n").split("\n") if line.strip()]


@router.message(AdminStock.waiting_content, F.document)
async def stock_from_file(message: Message, state: FSMContext, session: AsyncSession, bot: Bot) -> None:
    doc = message.document
    is_zip = (doc.file_name or "").lower().endswith(".zip")
    if doc.file_size and doc.file_size > (MAX_STOCK_ZIP if is_zip else MAX_STOCK_FILE):
        await message.answer(f"File quá lớn (tối đa {'20' if is_zip else '5'}MB).", reply_markup=kb.cancel())
        return
    data = (await bot.download(doc)).read()
    if is_zip:
        try:
            items = await asyncio.to_thread(stock_files.items_from_zip, data)
        except stock_files.StockFileError as exc:
            await message.answer(f"❌ {esc(str(exc))}", reply_markup=kb.cancel())
            return
        await _save_stock(message, state, session, [stock_files.encode(i.name, i.data) for i in items], unit="file")
        return
    try:
        raw = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        await message.answer(
            "File phải là text UTF-8 (hoặc .zip: mỗi file trong zip = 1 item).", reply_markup=kb.cancel()
        )
        return
    await _save_stock(message, state, session, _split_lines(raw))


@router.message(AdminStock.waiting_content, F.text)
async def stock_from_text(message: Message, state: FSMContext, session: AsyncSession) -> None:
    await _save_stock(message, state, session, _split_lines(message.text))


async def _save_stock(
    message: Message, state: FSMContext, session: AsyncSession, lines: list[str], unit: str = "item"
) -> None:
    if not lines:
        await message.answer("Không có dòng nào hợp lệ.", reply_markup=kb.cancel())
        return
    data = await state.get_data()
    repo = CatalogRepo(session)
    p = await repo.get_product(data["product_id"])
    if p is None:
        await state.clear()
        await message.answer("Không tìm thấy sản phẩm")
        return
    await repo.add_stock(p.id, lines)
    await session.commit()
    added = data.get("added", 0) + len(lines)
    await state.update_data(added=added)
    total = await repo.stock_count(p.id)
    await message.answer(
        f"✅ Đã thêm <b>{len(lines)}</b> {unit} (phiên này: {added}). Tồn kho <b>{esc(p.name)}</b>: <b>{total}</b>.\n"
        "Gửi tiếp hoặc bấm Hủy để kết thúc.",
        reply_markup=kb.cancel(),
    )
