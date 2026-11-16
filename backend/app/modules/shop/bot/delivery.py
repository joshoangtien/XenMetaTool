from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import BufferedInputFile, FSInputFile
from loguru import logger

from app.modules.shop.bot import texts
from app.modules.shop.config import Settings
from app.modules.shop.db.models import DeliveryType, Product
from app.modules.shop.services import stock_files
from app.modules.shop.services.files import stored_path
from app.modules.shop.utils.formatting import esc

_MAX_MESSAGE_LEN = 3500
#: stored file name -> Telegram file_id (gửi lại không cần upload; DB cũng lưu khi có session)
_file_ids: dict[str, str] = {}


async def send_items(bot: Bot, chat_id: int, order_code: str, contents: list[str], inline_limit: int) -> None:
    """Ít hàng thì gửi trong tin nhắn, nhiều thì gửi file .txt. Hàng dạng file gửi nguyên file (nhiều file -> 1 zip)."""
    if not contents:
        return
    lines, file_items = stock_files.split(contents)
    if lines:
        await _send_lines(bot, chat_id, order_code, lines, inline_limit)
    if len(file_items) == 1:
        item = file_items[0]
        await bot.send_document(
            chat_id,
            BufferedInputFile(item.data, filename=item.name),
            caption=texts.DELIVERY_FILE_ITEM.format(code=order_code),
        )
    elif file_items:
        await bot.send_document(
            chat_id,
            BufferedInputFile(stock_files.bundle(file_items), filename=f"{order_code}.zip"),
            caption=texts.DELIVERY_FILE_BUNDLE.format(code=order_code, count=len(file_items)),
        )


async def _send_lines(bot: Bot, chat_id: int, order_code: str, contents: list[str], inline_limit: int) -> None:
    body = "\n".join(f"<code>{esc(c)}</code>" for c in contents)
    header = texts.DELIVERY_HEADER.format(code=order_code)
    if len(contents) <= inline_limit and len(header) + len(body) <= _MAX_MESSAGE_LEN:
        await bot.send_message(chat_id, header + body)
        return
    data = ("\n".join(contents) + "\n").encode()
    await bot.send_document(
        chat_id,
        BufferedInputFile(data, filename=f"{order_code}.txt"),
        caption=texts.DELIVERY_FILE_CAPTION.format(code=order_code, count=len(contents)),
    )


def has_extras(product: Product | None) -> bool:
    return product is not None and bool(product.delivery_note.strip() or product.file_path)


async def send_product_extras(
    bot: Bot, chat_id: int, product: Product | None, order_code: str, settings: Settings
) -> str | None:
    """Gửi nội dung cố định / nội dung gửi kèm + file của sản phẩm.
    Trả về file_id mới nếu vừa upload file lên Telegram (để caller lưu DB)."""
    if product is None:
        return None
    note = product.delivery_note.strip()
    if note:
        await bot.send_message(
            chat_id, texts.DELIVERY_NOTE.format(code=order_code, note=esc(note)), disable_web_page_preview=True
        )
    if not product.file_path:
        return None

    caption = texts.DELIVERY_FILE.format(code=order_code)
    file_id = product.file_tg_id or _file_ids.get(product.file_path)
    if file_id:
        try:
            await bot.send_document(chat_id, file_id, caption=caption)
            return None
        except TelegramBadRequest:
            _file_ids.pop(product.file_path, None)  # file_id hết hiệu lực -> upload lại

    try:
        path: Path = stored_path(settings, product.file_path)
    except ValueError:
        path = None
    if path is None or not path.exists():
        logger.error("Thiếu file giao hàng {} của sản phẩm {}", product.file_path, product.id)
        await bot.send_message(chat_id, texts.DELIVERY_FILE_MISSING)
        return None
    msg = await bot.send_document(chat_id, FSInputFile(path, filename=product.file_name or path.name), caption=caption)
    new_id = msg.document.file_id if msg.document else None
    if new_id:
        _file_ids[product.file_path] = new_id
    return new_id


async def deliver(
    bot: Bot,
    chat_id: int,
    order_code: str,
    contents: list[str],
    product: Product | None,
    settings: Settings,
    *,
    order_id: int | None = None,
) -> str | None:
    """Giao trọn đơn: hàng trong kho (nếu có) + nội dung/file của sản phẩm (+ nút kích hoạt nếu là key XenMeta)."""
    await send_items(bot, chat_id, order_code, contents, settings.delivery_inline_limit)
    file_id = await send_product_extras(bot, chat_id, product, order_code, settings)
    if product is not None and product.delivery_type == DeliveryType.LICENSE and order_id is not None:
        await bot.send_message(
            chat_id, texts.LICENSE_PROMPT.format(code=order_code), reply_markup=activate_key_kb(order_id)
        )
    return file_id


def activate_key_kb(order_id: int):
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    from app.modules.shop.bot.callbacks import LicenseCB

    kb = InlineKeyboardBuilder()
    kb.button(text=texts.BTN_ACTIVATE_KEY, callback_data=LicenseCB(action="act", id=order_id))
    return kb.as_markup()


async def send_bank_qr(message, settings: Settings, amount: int, memo: str, caption: str, reply_markup=None) -> None:
    """Gửi ảnh QR VietQR (tự tạo) kèm thông tin chuyển khoản. Lỗi ảnh thì vẫn gửi chữ."""
    from aiogram.types import BufferedInputFile

    from app.modules.shop.services.payment.vietqr import qr_png

    try:
        png = qr_png(settings.bank_bin, settings.bank_account_no, amount, memo)
        await message.answer_photo(
            BufferedInputFile(png, filename=f"QR_{memo}.png"), caption=caption, reply_markup=reply_markup
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Không gửi được ảnh QR ({}), gửi thông tin dạng chữ", exc)
        await message.answer(caption, reply_markup=reply_markup)
