"""Mã hóa nội dung hàng (account, key...) trước khi lưu vào DB."""

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

_cipher: Fernet | None = None


def init_cipher(key: str) -> None:
    global _cipher
    try:
        _cipher = Fernet(key.encode())
    except (ValueError, TypeError) as exc:
        raise ValueError(
            "STOCK_ENCRYPTION_KEY không hợp lệ. Tạo khóa bằng: "
            'python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
        ) from exc


def _get_cipher() -> Fernet:
    if _cipher is None:
        raise RuntimeError("Chưa gọi init_cipher() trước khi đọc/ghi hàng trong kho")
    return _cipher


class EncryptedText(TypeDecorator[str]):
    """Cột Text tự mã hóa khi ghi và giải mã khi đọc."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect) -> str | None:
        if value is None:
            return None
        return _get_cipher().encrypt(value.encode()).decode()

    def process_result_value(self, value: str | None, dialect) -> str | None:
        if value is None:
            return None
        try:
            return _get_cipher().decrypt(value.encode()).decode()
        except InvalidToken as exc:
            raise RuntimeError("Không giải mã được hàng trong kho — sai STOCK_ENCRYPTION_KEY?") from exc
