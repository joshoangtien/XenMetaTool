from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.shop.db.base import Base, TimestampMixin, str_enum
from app.modules.shop.db.models.enums import EventType


class Event(TimestampMixin, Base):
    """Chiến dịch có thời hạn: flash sale hoặc khuyến mãi nạp tiền."""

    __tablename__ = "shop_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    type: Mapped[EventType] = mapped_column(str_enum(EventType))
    percent: Mapped[int] = mapped_column(Integer)
    # Chỉ áp dụng cho SALE; None = toàn shop
    category_id: Mapped[int | None] = mapped_column(ForeignKey("shop_categories.id", ondelete="CASCADE"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


class AppSetting(Base):
    """Cấu hình key/value chỉnh được từ trang admin (vd cấu hình mini game)."""

    __tablename__ = "shop_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)


class GamePrize(TimestampMixin, Base):
    __tablename__ = "shop_game_prizes"

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(64))
    amount: Mapped[int] = mapped_column(BigInteger, default=0)  # 0 = giải "chúc may mắn"
    weight: Mapped[int] = mapped_column(Integer, default=1)  # tỉ lệ tương đối
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


class GameSpin(TimestampMixin, Base):
    __tablename__ = "shop_game_spins"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("shop_customers.id", ondelete="CASCADE"), index=True)
    prize_id: Mapped[int | None] = mapped_column(ForeignKey("shop_game_prizes.id", ondelete="SET NULL"))
    prize_label: Mapped[str] = mapped_column(String(64))
    cost: Mapped[int] = mapped_column(BigInteger, default=0)
    amount: Mapped[int] = mapped_column(BigInteger, default=0)


class CheckIn(TimestampMixin, Base):
    """Điểm danh hằng ngày. Unique (user, ngày) chặn nhận thưởng 2 lần kể cả khi bấm dồn dập."""

    __tablename__ = "shop_checkins"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_shop_checkins_user_day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("shop_customers.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)  # ngày theo giờ địa phương (TIMEZONE)
    streak: Mapped[int] = mapped_column(Integer)
    amount: Mapped[int] = mapped_column(BigInteger)
