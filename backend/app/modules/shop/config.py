import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def shared_database_url() -> str:
    """URL database của XenMetaTool, đọc thẳng biến môi trường (không nạp cả cấu hình XenMeta: container bot không
    cần các secret production của backend)."""
    url = os.environ.get("XENMETA_DATABASE_URL", "").strip()
    if url:
        return url
    from app.core.config import BACKEND_DIR

    data_dir = Path(os.environ.get("XENMETA_DATA_DIR") or BACKEND_DIR / "data")
    return f"sqlite:///{data_dir / 'xenmeta.db'}"


def async_database_url(url: str) -> str:
    """Chuyển URL sang driver async: Postgres -> psycopg (đã có sẵn, không cần asyncpg), SQLite -> aiosqlite."""
    for prefix in ("postgresql+asyncpg://", "postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    if url.startswith("sqlite:///"):
        return "sqlite+aiosqlite:///" + url.removeprefix("sqlite:///")
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Telegram
    bot_token: SecretStr
    admin_ids: Annotated[list[int], NoDecode] = Field(default_factory=list)
    support_username: str | None = None

    # Storage
    # Trống = dùng chung database của XenMetaTool (XENMETA_DATABASE_URL). URL cũ của bot (postgresql+asyncpg://…)
    # vẫn dùng được: tự đổi sang driver async psycopg.
    database_url: str = ""
    redis_url: str | None = "redis://localhost:6379/0"
    stock_encryption_key: SecretStr

    # Web server
    web_host: str = "0.0.0.0"  # noqa: S104 — trong container; compose chỉ publish ra 127.0.0.1
    web_port: int = 3400
    # URL public của web (vd https://shop.xenmeta.com) — dùng để tạo link đăng nhập trang admin
    web_base_url: str = "http://127.0.0.1:3400"
    # Khóa ký cookie phiên đăng nhập web. Bỏ trống = suy ra từ STOCK_ENCRYPTION_KEY
    web_secret_key: SecretStr | None = None

    # Top-up (bank transfer)
    topup_prefix: str = "NAP"
    topup_min_amount: int = 10_000
    order_hold_minutes: int = Field(default=15, ge=3, le=120)  # thời gian giữ hàng chờ chuyển khoản
    bank_bin: str | None = None
    bank_account_no: str | None = None
    bank_account_name: str | None = None
    sepay_api_key: SecretStr | None = None

    # Binance Pay USDT (tài khoản cá nhân): API key CHỈ ĐỌC để bot xem lịch sử Binance Pay và khớp giao dịch.
    # Bật/tắt, Pay ID, tỷ giá chỉnh trên web admin (Tiền → Binance Pay).
    binance_api_key: SecretStr | None = None
    binance_api_secret: SecretStr | None = None
    binance_api_base: str = "https://api.binance.com"
    binance_poll_seconds: int = Field(default=20, ge=10, le=300)

    # Thư mục dữ liệu (file tool/TUT upload từ web admin). Docker: volume /app/data
    data_dir: str = "data"
    # Tên hiển thị của trang blog public (/blog)
    blog_title: str = "Blog"
    max_upload_mb: int = Field(default=50, ge=1, le=50)  # bot Telegram gửi file tối đa 50MB

    # Misc
    timezone: str = "Asia/Ho_Chi_Minh"  # dùng cho thống kê/báo cáo theo ngày
    log_level: str = "INFO"
    throttle_rate: float = 0.5
    delivery_inline_limit: int = 10
    low_stock_threshold: int = 5
    referral_percent: int = Field(default=0, ge=0, le=100)

    @field_validator("admin_ids", mode="before")
    @classmethod
    def _split_admin_ids(cls, value: object) -> object:
        if isinstance(value, str):
            return [int(part) for part in value.replace(" ", "").split(",") if part]
        if isinstance(value, int):
            return [value]
        return value

    @field_validator("redis_url", "support_username", "bank_bin", "bank_account_no", "bank_account_name", mode="before")
    @classmethod
    def _empty_to_none(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("sepay_api_key", "web_secret_key", "binance_api_key", "binance_api_secret", mode="before")
    @classmethod
    def _empty_secret_to_none(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("topup_prefix")
    @classmethod
    def _upper_prefix(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("database_url")
    @classmethod
    def _shared_async_url(cls, value: str) -> str:
        return async_database_url(value or shared_database_url())

    @field_validator("web_base_url")
    @classmethod
    def _strip_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def bank_configured(self) -> bool:
        return bool(self.bank_bin and self.bank_account_no)

    @property
    def binance_keys_configured(self) -> bool:
        return bool(self.binance_api_key and self.binance_api_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
