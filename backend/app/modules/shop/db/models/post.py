from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, false, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.shop.db.base import Base, TimestampMixin


class Post(TimestampMixin, Base):
    """Bài blog soạn bằng Tiptap trên web admin; có thể chia sẻ công khai (tùy chọn mật khẩu)."""

    __tablename__ = "shop_posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), default="", server_default="")
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    #: Tài liệu Tiptap (JSON) — nguồn duy nhất, HTML public được render lại từ đây qua whitelist
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    #: Mô tả ngắn cho trang danh sách + thẻ chia sẻ (để trống = tự lấy đoạn đầu)
    summary: Mapped[str] = mapped_column(String(300), default="", server_default="")
    cover_url: Mapped[str | None] = mapped_column(String(300))
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: Hiện trong trang /blog (tắt = chỉ ai có link mới xem được)
    is_listed: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    #: scrypt hash; None = không đặt mật khẩu
    password_hash: Mapped[str | None] = mapped_column(String(200))
    views: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    word_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
