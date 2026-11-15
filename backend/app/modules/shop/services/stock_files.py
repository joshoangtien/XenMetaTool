"""Hàng dạng file (cookie .txt, profile…): mỗi item kho là nguyên một file.

Nội dung item lưu trong `StockItem.content` (đã mã hóa) theo dạng:

    @@file:<t|b>:<tên file>\\n<payload>

`t` = text giữ nguyên, `b` = bytes mã hóa base64 (file nhị phân hoặc thư mục đã đóng zip).
Item dạng dòng không bao giờ chứa xuống dòng nên không thể nhầm với item file.
"""

from __future__ import annotations

import base64
import io
import posixpath
import zipfile
from dataclasses import dataclass

from app.modules.shop.services.errors import ServiceError
from app.modules.shop.services.files import safe_display_name

PREFIX = "@@file:"
MAX_ITEM_BYTES = 5 * 1024 * 1024  # 1 item (1 file / 1 thư mục) tối đa 5MB
MAX_TOTAL_BYTES = 200 * 1024 * 1024  # tổng dung lượng giải nén của 1 zip (chống zip bomb)
_JUNK_NAMES = {".ds_store", "thumbs.db", "desktop.ini"}


class StockFileError(ServiceError):
    pass


@dataclass(frozen=True)
class FileItem:
    name: str
    data: bytes

    @property
    def size(self) -> int:
        return len(self.data)


# ---------------- encode / decode ----------------


def encode(name: str, data: bytes) -> str:
    name = safe_display_name(name).replace("\n", " ")
    text = _as_text(data)
    if text is not None:
        return f"{PREFIX}t:{name}\n{text}"
    return f"{PREFIX}b:{name}\n{base64.b64encode(data).decode()}"


def decode(content: str) -> FileItem | None:
    """Trả về FileItem nếu content là item dạng file, ngược lại None."""
    if not content.startswith(PREFIX) or "\n" not in content:
        return None
    head, payload = content.split("\n", 1)
    kind, sep, name = head[len(PREFIX) :].partition(":")
    if not sep or kind not in ("t", "b"):
        return None
    try:
        data = payload.encode() if kind == "t" else base64.b64decode(payload, validate=True)
    except ValueError:
        return None
    return FileItem(name or "file", data)


def is_file(content: str) -> bool:
    return decode(content) is not None


def label(content: str) -> str:
    """Mô tả ngắn để hiển thị (web admin, lịch sử bảo hành)."""
    item = decode(content)
    if item is None:
        return content
    return f"📎 {item.name} ({_human(item.size)})"


def split(contents: list[str]) -> tuple[list[str], list[FileItem]]:
    """Tách danh sách hàng thành (dòng text, file)."""
    lines: list[str] = []
    file_items: list[FileItem] = []
    for c in contents:
        item = decode(c)
        if item is None:
            lines.append(c)
        else:
            file_items.append(item)
    return lines, file_items


def bundle(file_items: list[FileItem]) -> bytes:
    """Đóng nhiều file thành 1 zip để gửi khách (tên trùng thì đánh số)."""
    buf = io.BytesIO()
    used: set[str] = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, item in enumerate(file_items, 1):
            zf.writestr(_unique(item.name, used, i), item.data)
    return buf.getvalue()


# ---------------- import từ zip ----------------


def items_from_upload(filename: str, data: bytes) -> list[FileItem]:
    """1 file upload -> danh sách item. File .zip được bung ra, file khác = 1 item."""
    if not data:
        return []
    if filename.lower().endswith(".zip") or zipfile.is_zipfile(io.BytesIO(data)):
        return items_from_zip(data)
    _check_size(filename, len(data))
    return [FileItem(safe_display_name(filename), data)]


def items_from_zip(data: bytes) -> list[FileItem]:
    """Tự nhận biết mỗi item trong zip.

    - Bỏ qua file rác (__MACOSX, .DS_Store, file ẩn, file rỗng).
    - Nếu mọi thứ nằm trong 1 thư mục gốc chung (zip cả folder) thì bỏ thư mục đó đi.
    - Mỗi mục ở cấp trên cùng là 1 item: file -> 1 item; thư mục -> 1 item
      (thư mục chỉ có 1 file thì giao thẳng file đó, nhiều file thì đóng thành <tên thư mục>.zip).
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise StockFileError("File zip bị lỗi hoặc không phải zip") from exc

    with zf:
        entries: list[tuple[list[str], zipfile.ZipInfo]] = []
        total = 0
        for info in zf.infolist():
            if info.is_dir() or info.flag_bits & 0x1:
                if info.flag_bits & 0x1:
                    raise StockFileError("Zip có mật khẩu — hãy nén lại không đặt mật khẩu")
                continue
            parts = [p for p in _fix_name(info).replace("\\", "/").split("/") if p not in ("", ".")]
            if not parts or ".." in parts or _is_junk(parts) or info.file_size == 0:
                continue
            total += info.file_size
            if total > MAX_TOTAL_BYTES:
                raise StockFileError("Zip giải nén quá lớn (tối đa 200MB)")
            entries.append((parts, info))

        if not entries:
            raise StockFileError("Zip không có file nào dùng được")

        # zip cả folder: bỏ các thư mục gốc chung (chỉ khi còn lại > 1 mục ở cấp trên)
        while all(len(p) > 1 for p, _ in entries) and len({p[0] for p, _ in entries}) == 1:
            entries = [(p[1:], i) for p, i in entries]

        groups: dict[str, list[tuple[list[str], zipfile.ZipInfo]]] = {}
        for parts, info in entries:
            key = parts[0] if len(parts) > 1 else "\0" + parts[0]
            groups.setdefault(key, []).append((parts, info))

        items: list[FileItem] = []
        for key, members in sorted(groups.items(), key=lambda kv: _natural(kv[0].lstrip("\0"))):
            if key.startswith("\0") or len(members) == 1:
                parts, info = members[0]
                _check_size(parts[-1], info.file_size)
                items.append(FileItem(safe_display_name(parts[-1]), zf.read(info)))
                continue
            size = sum(i.file_size for _, i in members)
            _check_size(key, size)
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
                for parts, info in members:
                    out.writestr(posixpath.join(*parts), zf.read(info))
            items.append(FileItem(safe_display_name(key) + ".zip", buf.getvalue()))
    return items


# ---------------- helpers ----------------


def _as_text(data: bytes) -> str | None:
    if b"\0" in data:
        return None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    # chuỗi text phải encode lại đúng y hệt (tránh mất BOM / \r)
    return text if text.encode() == data else None


def _fix_name(info: zipfile.ZipInfo) -> str:
    """Zip tạo trên Windows không bật cờ UTF-8: Python đọc tên theo cp437 -> thử đọc lại theo UTF-8."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return info.filename


def _is_junk(parts: list[str]) -> bool:
    if parts[0] == "__MACOSX":
        return True
    return any(p.startswith(".") for p in parts) or parts[-1].lower() in _JUNK_NAMES


def _check_size(name: str, size: int) -> None:
    if size > MAX_ITEM_BYTES:
        raise StockFileError(f"{safe_display_name(name)}: mỗi item tối đa 5MB")


def _natural(s: str) -> list:
    import re

    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def _unique(name: str, used: set[str], index: int) -> str:
    candidate = name
    if candidate in used:
        stem, dot, ext = name.rpartition(".")
        candidate = f"{stem}_{index}.{ext}" if dot and stem else f"{name}_{index}"
    used.add(candidate)
    return candidate


def _human(size: int) -> str:
    for unit in ("B", "KB", "MB"):
        if size < 1024 or unit == "MB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size} B"
