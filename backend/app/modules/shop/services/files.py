"""Lưu file tool/TUT upload từ web admin vào DATA_DIR/files (tên ngẫu nhiên, không dùng tên người dùng gửi)."""

import contextlib
import re
import secrets
from pathlib import Path
from urllib.parse import unquote

from app.modules.shop.config import Settings
from app.modules.shop.services.errors import ServiceError

_STORED_RE = re.compile(r"^[0-9a-f]{32}(\.[a-z0-9]{1,10})?$")
_CHUNK = 256 * 1024


class FileTooLarge(ServiceError):
    pass


def files_dir(settings: Settings) -> Path:
    path = Path(settings.data_dir) / "files"
    path.mkdir(parents=True, exist_ok=True)
    return path


def stored_path(settings: Settings, stored_name: str) -> Path:
    if not _STORED_RE.match(stored_name):
        raise ValueError("Tên file lưu trữ không hợp lệ")
    return files_dir(settings) / stored_name


def safe_display_name(name: str) -> str:
    """Tên hiển thị khi gửi cho khách: bỏ đường dẫn và ký tự điều khiển."""
    if re.search(r"%[0-9A-Fa-f]{2}", name):
        name = unquote(name)  # một số client percent-encode tên file trong multipart
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(c for c in name if c.isprintable() and c not in '<>:"|?*').strip(" .")
    return name[:200] or "file"


async def save_stream(settings: Settings, original_name: str, reader) -> tuple[str, str, int]:
    """Đọc multipart field theo từng khúc và lưu. Trả về (tên lưu, tên hiển thị, kích thước)."""
    display = safe_display_name(original_name)
    suffix = Path(display).suffix.lower()
    suffix = suffix if re.fullmatch(r"\.[a-z0-9]{1,10}", suffix) else ""
    stored = secrets.token_hex(16) + suffix
    target = files_dir(settings) / stored
    limit = settings.max_upload_mb * 1024 * 1024
    size = 0
    try:
        with target.open("wb") as fh:
            while chunk := await reader.read_chunk(_CHUNK):
                size += len(chunk)
                if size > limit:
                    raise FileTooLarge(f"File vượt quá {settings.max_upload_mb}MB (giới hạn gửi file của bot Telegram)")
                fh.write(chunk)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    if size == 0:
        target.unlink(missing_ok=True)
        raise ServiceError("File rỗng")
    return stored, display, size


def remove_stored(settings: Settings, stored_name: str | None) -> None:
    if stored_name:
        with contextlib.suppress(ValueError):
            stored_path(settings, stored_name).unlink(missing_ok=True)
