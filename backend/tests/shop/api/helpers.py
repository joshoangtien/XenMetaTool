"""Tương thích với helper của test web cũ: client API mới đã đăng nhập sẵn bằng tài khoản XenMeta."""

ADMIN = 900
H: dict[str, str] = {}


async def login(client) -> None:
    """No-op: fixture `client` đã đăng nhập admin XenMeta."""
