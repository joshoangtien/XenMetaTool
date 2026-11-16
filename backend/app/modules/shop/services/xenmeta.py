"""Cầu nối shop ↔ XenMetaTool (cùng database).

- Bán key nâng cấp XenMetaTool: sản phẩm kiểu LICENSE sinh key mới vào bảng `license_key` ngay trong
  transaction của đơn hàng; key được giao như hàng trong kho (StockItem đã bán) nên tải lại/bảo hành dùng chung.
- Liên kết khách Telegram với tài khoản XenMeta bằng mã 1 lần (web tạo, bot tiêu thụ).
- Kích hoạt key từ bot cho tài khoản đã liên kết (cùng quy tắc với trang Key nâng cấp của XenMeta).

Chỉ dùng SQLAlchemy core trên các bảng của XenMeta để chạy được trên AsyncSession của shop (bot và backend).
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.plans import PLANS, get_plan
from app.db.types import new_id
from app.modules.auth.models import User as XUser
from app.modules.licenses import keys
from app.modules.licenses.models import LicenseKey, LicenseRedemption
from app.modules.licenses.service import plan_expiry
from app.modules.shop.db.models import LinkToken, Order, Product, StockItem, StockStatus, User
from app.modules.shop.services.errors import ServiceError

LICENSE_KEY = LicenseKey.__table__
REDEMPTION = LicenseRedemption.__table__
XUSER = XUser.__table__

LINK_TTL = timedelta(minutes=15)
LINK_PREFIX = "link_"


class LicenseError(ServiceError):
    pass


def order_note(order_id: int) -> str:
    return f"shop-order:{order_id}"


def paid_plans() -> list[str]:
    return [p.id for p in sorted(PLANS.values(), key=lambda p: p.rank) if p.rank > 0]


def validate_license_product(plan: str | None, days: int | None) -> None:
    if plan not in paid_plans():
        raise LicenseError(f"Gói XenMetaTool phải là: {', '.join(paid_plans())}")
    if days is not None and not 1 <= days <= 3650:
        raise LicenseError("Số ngày của key phải từ 1 đến 3650 (để trống = trọn đời)")


def plan_label(plan: str | None, days: int | None) -> str:
    name = (plan or "?").capitalize()
    return f"{name} · {'trọn đời' if days is None else f'{days} ngày'}"


# ---------------- bán key ----------------


async def issue_keys(session: AsyncSession, product: Product, order: Order, quantity: int) -> list[StockItem]:
    """Sinh `quantity` key cho đơn (chưa commit). Trả về các StockItem đã bán chứa key (để giao như hàng kho)."""
    validate_license_product(product.license_plan, product.license_days)
    now = datetime.now(UTC)
    items: list[StockItem] = []
    for _ in range(quantity):
        key = keys.generate()
        await session.execute(
            insert(LICENSE_KEY).values(
                id=new_id(),
                key_hash=keys.hash_key(keys.normalize(key) or ""),
                display=keys.display_prefix(key),
                plan=product.license_plan,
                duration_days=product.license_days,
                max_uses=1,
                uses=0,
                note=order_note(order.id),
                created_at=now,
            )
        )
        item = StockItem(product_id=product.id, content=key, status=StockStatus.SOLD, order_id=order.id, sold_at=now)
        session.add(item)
        items.append(item)
    await session.flush()
    return items


async def revoke_order_keys(session: AsyncSession, order_id: int) -> int:
    """Đơn bị hủy/hoàn tiền: key chưa dùng không kích hoạt được nữa (gói đã kích hoạt vẫn giữ). Chưa commit."""
    res = await session.execute(
        update(LICENSE_KEY)
        .where(LICENSE_KEY.c.note == order_note(order_id), LICENSE_KEY.c.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    return res.rowcount or 0


# ---------------- liên kết tài khoản ----------------


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def create_link_token(session: AsyncSession, xenmeta_user_id: str) -> tuple[str, datetime]:
    """Mã mới cho deep link t.me/<bot>?start=link_<mã> (dùng 1 lần, hết hạn sau 15 phút). Commit luôn."""
    now = datetime.now(UTC)
    await session.execute(
        delete(LinkToken).where(LinkToken.expires_at <= now).execution_options(synchronize_session=False)
    )
    await session.execute(delete(LinkToken).where(LinkToken.xenmeta_user_id == xenmeta_user_id))
    token = secrets.token_urlsafe(24)  # ký tự [A-Za-z0-9_-], vừa giới hạn 64 ký tự của deep link
    expires = now + LINK_TTL
    session.add(LinkToken(token_hash=_hash(token), xenmeta_user_id=xenmeta_user_id, expires_at=expires))
    await session.commit()
    return token, expires


@dataclass
class LinkedAccount:
    user_id: str
    email: str
    name: str
    plan: str
    plan_expires_at: datetime | None


async def xenmeta_account(session: AsyncSession, xenmeta_user_id: str | None) -> LinkedAccount | None:
    if not xenmeta_user_id:
        return None
    row = (
        await session.execute(
            select(
                XUSER.c.id, XUSER.c.email, XUSER.c.name, XUSER.c.plan, XUSER.c.plan_expires_at, XUSER.c.is_active
            ).where(XUSER.c.id == xenmeta_user_id)
        )
    ).first()
    if row is None or not row.is_active:
        return None
    return LinkedAccount(row.id, row.email, row.name, row.plan, row.plan_expires_at)


async def consume_link_token(session: AsyncSession, customer: User, token: str) -> LinkedAccount:
    """Bot nhận /start link_<mã>: gắn khách Telegram với tài khoản XenMeta. Commit luôn.

    Kiểm tra trước khi ghi nên lỗi nhập mã không rollback session của handler (không làm hết hạn object `user`).
    Mã dùng 1 lần nhờ DELETE có điều kiện: 2 lần bấm song song chỉ 1 lần thắng."""
    customer_id = customer.id
    now = datetime.now(UTC)
    row = (await session.execute(select(LinkToken).where(LinkToken.token_hash == _hash(token)))).scalar_one_or_none()
    if row is None or _aware(row.expires_at) <= now:
        raise LicenseError("Mã liên kết không đúng hoặc đã hết hạn — tạo mã mới trong XenMetaTool (Hồ sơ)")
    account = await xenmeta_account(session, row.xenmeta_user_id)
    if account is None:
        raise LicenseError("Tài khoản XenMetaTool không còn hoạt động")
    try:
        used = await session.execute(
            delete(LinkToken)
            .where(LinkToken.token_hash == row.token_hash, LinkToken.expires_at > now)
            .execution_options(synchronize_session=False)
        )
        if not used.rowcount:
            raise LicenseError("Mã liên kết đã được dùng")
        # 1 tài khoản XenMeta ↔ 1 Telegram: gỡ liên kết cũ (nếu có) trước khi gắn
        await session.execute(
            update(User)
            .where(User.xenmeta_user_id == account.user_id, User.id != customer_id)
            .values(xenmeta_user_id=None)
        )
        await session.execute(update(User).where(User.id == customer_id).values(xenmeta_user_id=account.user_id))
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    customer.xenmeta_user_id = account.user_id
    return account


async def linked_customer(session: AsyncSession, xenmeta_user_id: str) -> User | None:
    return (await session.execute(select(User).where(User.xenmeta_user_id == xenmeta_user_id))).scalar_one_or_none()


async def unlink(session: AsyncSession, *, xenmeta_user_id: str | None = None, customer_id: int | None = None) -> bool:
    stmt = update(User)
    if xenmeta_user_id is not None:
        stmt = stmt.where(User.xenmeta_user_id == xenmeta_user_id)
    elif customer_id is not None:
        stmt = stmt.where(User.id == customer_id, User.xenmeta_user_id.is_not(None))
    else:
        return False
    res = await session.execute(stmt.values(xenmeta_user_id=None))
    await session.commit()
    return bool(res.rowcount)


# ---------------- kích hoạt key từ bot ----------------


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=UTC) if dt is not None and dt.tzinfo is None else dt


@dataclass
class Activation:
    plan: str
    expires_at: datetime | None
    email: str


async def order_keys(session: AsyncSession, order_id: int) -> list[tuple[str, str, bool]]:
    """[(key, display, đã dùng/thu hồi?)] của đơn — key đọc từ hàng đã giao, trạng thái từ license_key."""
    items = list(
        (
            await session.execute(
                select(StockItem)
                .where(StockItem.order_id == order_id, StockItem.status == StockStatus.SOLD)
                .order_by(StockItem.id)
            )
        ).scalars()
    )
    out = []
    for item in items:
        body = keys.normalize(item.content)
        if body is None:
            continue
        row = (
            await session.execute(
                select(LICENSE_KEY.c.uses, LICENSE_KEY.c.max_uses, LICENSE_KEY.c.revoked_at).where(
                    LICENSE_KEY.c.key_hash == keys.hash_key(body)
                )
            )
        ).first()
        done = row is None or row.revoked_at is not None or row.uses >= row.max_uses
        out.append((item.content, keys.display_prefix(item.content), done))
    return out


async def redeem_for(session: AsyncSession, xenmeta_user_id: str, raw_key: str) -> Activation:
    """Kích hoạt key cho tài khoản XenMeta (giống licenses.service.redeem, chạy trên AsyncSession). Commit luôn."""
    body = keys.normalize(raw_key)
    if body is None:
        raise LicenseError("Key không đúng định dạng")
    now = datetime.now(UTC)
    # kiểm tra trước (không ghi gì) — lỗi ở đây không rollback session của handler.
    # Khóa dòng user để 2 lần kích hoạt song song không tính hạn từ cùng một mốc.
    key = (await session.execute(select(LICENSE_KEY).where(LICENSE_KEY.c.key_hash == keys.hash_key(body)))).first()
    if key is None or key.revoked_at or (key.expires_at and _aware(key.expires_at) <= now):
        raise LicenseError("Key không hợp lệ, đã hết hạn hoặc đã bị thu hồi")
    user = (await session.execute(select(XUSER).where(XUSER.c.id == xenmeta_user_id).with_for_update())).first()
    if user is None or not user.is_active:
        raise LicenseError("Tài khoản XenMetaTool không còn hoạt động")
    used = await session.execute(
        select(REDEMPTION.c.id).where(REDEMPTION.c.key_id == key.id, REDEMPTION.c.user_id == user.id)
    )
    if used.first():
        raise LicenseError("Tài khoản này đã dùng key này rồi")

    user_expires = _aware(user.plan_expires_at)
    current = "free" if user_expires and user_expires <= now else (user.plan or "free")
    target = get_plan(key.plan)
    if get_plan(current).rank > target.rank:
        raise LicenseError(f"Tài khoản đang ở gói {current}, cao hơn {target.id} — không cần kích hoạt")

    try:
        claimed = (
            await session.execute(
                update(LICENSE_KEY)
                .where(LICENSE_KEY.c.id == key.id, LICENSE_KEY.c.uses < LICENSE_KEY.c.max_uses)
                .values(uses=LICENSE_KEY.c.uses + 1)
            )
        ).rowcount
        if not claimed:
            raise LicenseError("Key đã được dùng hết lượt")

        expires = plan_expiry(current, target.id, user_expires, key.duration_days, now)
        await session.execute(
            insert(REDEMPTION).values(
                id=new_id(),
                key_id=key.id,
                user_id=user.id,
                plan=target.id,
                previous_plan=current,
                plan_expires_at=expires,
                redeemed_at=now,
            )
        )
        await session.execute(
            update(XUSER).where(XUSER.c.id == user.id).values(plan=target.id, plan_expires_at=expires)
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise LicenseError("Tài khoản này đã dùng key này rồi") from None
    except Exception:
        await session.rollback()
        raise
    return Activation(target.id, expires, user.email)
