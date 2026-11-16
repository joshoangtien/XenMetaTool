"""Bảo hành: thời hạn theo sản phẩm (chốt vào đơn lúc mua), yêu cầu bảo hành và xử lý (đổi / hoàn / từ chối)."""

import calendar
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import (
    ClaimStatus,
    DeliveryType,
    Order,
    OrderStatus,
    Product,
    StockStatus,
    TransactionType,
    WarrantyClaim,
    WarrantyUnit,
)
from app.modules.shop.db.repositories import CatalogRepo
from app.modules.shop.services import stock_files, wallet, xenmeta
from app.modules.shop.services.errors import OutOfStock, ServiceError

UNIT_LABELS = {
    WarrantyUnit.HOUR: "giờ",
    WarrantyUnit.DAY: "ngày",
    WarrantyUnit.MONTH: "tháng",
    WarrantyUnit.YEAR: "năm",
}
MAX_VALUE = {WarrantyUnit.HOUR: 24 * 365, WarrantyUnit.DAY: 3650, WarrantyUnit.MONTH: 120, WarrantyUnit.YEAR: 10}


class WarrantyError(ServiceError):
    pass


def label(unit: WarrantyUnit, value: int) -> str:
    if unit == WarrantyUnit.LIFETIME:
        return "Trọn đời"
    if unit == WarrantyUnit.NONE or value <= 0:
        return "Không bảo hành"
    return f"{value} {UNIT_LABELS[unit]}"


def validate(unit: WarrantyUnit, value: int) -> int:
    """Chuẩn hóa giá trị; raise nếu không hợp lệ."""
    if unit in (WarrantyUnit.NONE, WarrantyUnit.LIFETIME):
        return 0
    if not 1 <= value <= MAX_VALUE[unit]:
        raise WarrantyError(f"Thời hạn bảo hành phải từ 1 đến {MAX_VALUE[unit]} {UNIT_LABELS[unit]}")
    return value


def _add_months(dt: datetime, months: int) -> datetime:
    month_index = dt.month - 1 + months
    year, month = dt.year + month_index // 12, month_index % 12 + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)


def compute_until(unit: WarrantyUnit, value: int, start: datetime) -> datetime | None:
    if unit == WarrantyUnit.HOUR:
        return start + timedelta(hours=value)
    if unit == WarrantyUnit.DAY:
        return start + timedelta(days=value)
    if unit == WarrantyUnit.MONTH:
        return _add_months(start, value)
    if unit == WarrantyUnit.YEAR:
        return _add_months(start, value * 12)
    return None


def snapshot(order: Order, product: Product) -> None:
    """Chốt điều kiện bảo hành của sản phẩm vào đơn (admin sửa sản phẩm sau này không ảnh hưởng)."""
    order.warranty_unit = product.warranty_unit
    order.warranty_value = product.warranty_value


def activate(order: Order, delivered_at: datetime) -> None:
    """Bắt đầu tính bảo hành từ lúc giao hàng."""
    order.warranty_until = compute_until(order.warranty_unit, order.warranty_value, delivered_at)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


@dataclass
class WarrantyState:
    has_warranty: bool
    active: bool
    lifetime: bool = False
    until: datetime | None = None
    label: str = ""


def state(order: Order, now: datetime | None = None) -> WarrantyState:
    lbl = label(order.warranty_unit, order.warranty_value)
    if order.warranty_unit == WarrantyUnit.NONE or order.status != OrderStatus.COMPLETED:
        return WarrantyState(order.warranty_unit != WarrantyUnit.NONE, False, label=lbl)
    if order.warranty_unit == WarrantyUnit.LIFETIME:
        return WarrantyState(True, True, lifetime=True, label=lbl)
    if order.warranty_until is None:
        return WarrantyState(True, False, label=lbl)
    until = _aware(order.warranty_until)
    return WarrantyState(True, (now or datetime.now(UTC)) < until, until=until, label=lbl)


async def open_claim_for(session: AsyncSession, order_id: int) -> WarrantyClaim | None:
    stmt = select(WarrantyClaim).where(WarrantyClaim.order_id == order_id, WarrantyClaim.status == ClaimStatus.OPEN)
    return (await session.execute(stmt)).scalars().first()


async def create_claim(
    session: AsyncSession, order_id: int, user_id: int, reason: str, photo_file_id: str | None = None
) -> WarrantyClaim:
    order = await session.get(Order, order_id)
    if order is None or order.user_id != user_id:
        raise WarrantyError("Không tìm thấy đơn")
    st = state(order)
    if not st.has_warranty:
        raise WarrantyError("Sản phẩm này không có bảo hành")
    if not st.active:
        raise WarrantyError("Đơn đã hết hạn bảo hành")
    if await open_claim_for(session, order_id) is not None:
        raise WarrantyError("Đơn này đang có yêu cầu bảo hành chờ xử lý")
    claim = WarrantyClaim(order_id=order_id, user_id=user_id, reason=reason[:2000], photo_file_id=photo_file_id)
    session.add(claim)
    await session.commit()
    return claim


async def _lock_open_claim(session: AsyncSession, claim_id: int) -> tuple[WarrantyClaim, Order]:
    stmt = (
        select(WarrantyClaim)
        .where(WarrantyClaim.id == claim_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    claim = (await session.execute(stmt)).scalar_one_or_none()
    if claim is None:
        raise WarrantyError("Không tìm thấy yêu cầu bảo hành")
    if claim.status != ClaimStatus.OPEN:
        raise WarrantyError("Yêu cầu đã được xử lý")
    order = await session.get(Order, claim.order_id)
    return claim, order


def _close(claim: WarrantyClaim, status: ClaimStatus, admin_id: int, resolution: str | None) -> None:
    claim.status = status
    claim.resolution = resolution
    claim.resolved_by = admin_id
    claim.resolved_at = datetime.now(UTC)


@dataclass
class ReplaceResult:
    claim: WarrantyClaim
    order: Order
    contents: list[str] = field(default_factory=list)


async def resolve_replace(
    session: AsyncSession,
    claim_id: int,
    admin_id: int,
    *,
    quantity: int = 0,
    content: str = "",
    note: str = "",
) -> ReplaceResult:
    """Đổi hàng: lấy `quantity` item mới từ kho của sản phẩm (gắn vào đơn gốc) và/hoặc nội dung nhập tay."""
    try:
        claim, order = await _lock_open_claim(session, claim_id)
        contents: list[str] = []
        if quantity > 0:
            if order.product_id is None:
                raise WarrantyError("Sản phẩm đã bị xóa, hãy nhập nội dung thay thế bằng tay")
            product = await CatalogRepo(session).get_product(order.product_id)
            if product is not None and product.delivery_type == DeliveryType.LICENSE:
                items = await xenmeta.issue_keys(session, product, order, quantity)  # key mới, gắn vào đơn gốc
            else:
                items = await CatalogRepo(session).lock_available_stock(order.product_id, quantity)
                if len(items) < quantity:
                    raise OutOfStock(available=len(items))
                now = datetime.now(UTC)
                for item in items:
                    item.status = StockStatus.SOLD
                    item.order_id = order.id
                    item.sold_at = now
            contents = [i.content for i in items]
        content = content.strip()
        if content:
            contents.extend(line for line in content.splitlines() if line.strip())
        if not contents:
            raise WarrantyError("Chọn số lượng lấy từ kho hoặc nhập nội dung thay thế")
        resolution = "\n".join(stock_files.label(c) for c in contents)
        if note.strip():
            resolution = f"{note.strip()}\n---\n{resolution}"
        _close(claim, ClaimStatus.REPLACED, admin_id, resolution)
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return ReplaceResult(claim, order, contents)


async def refunded_total(session: AsyncSession, order_id: int) -> int:
    stmt = select(func.coalesce(func.sum(WarrantyClaim.refund_amount), 0)).where(WarrantyClaim.order_id == order_id)
    return int((await session.execute(stmt)).scalar_one())


async def resolve_refund(
    session: AsyncSession, claim_id: int, admin_id: int, amount: int, note: str = ""
) -> tuple[WarrantyClaim, Order, int]:
    """Hoàn tiền vào ví (tối đa phần chưa hoàn của đơn). Trả về (claim, order, số dư mới)."""
    try:
        claim, order = await _lock_open_claim(session, claim_id)
        remaining = order.total - await refunded_total(session, order.id)
        if not 1 <= amount <= remaining:
            raise WarrantyError(f"Số tiền hoàn phải từ 1đ đến {remaining:,}đ".replace(",", "."))
        tx = await wallet.change_balance(
            session,
            order.user_id,
            amount,
            TransactionType.WARRANTY_REFUND,
            ref=f"claim:{claim.id}",
            note=f"Bảo hành đơn {order.code}",
        )
        claim.refund_amount = amount
        _close(claim, ClaimStatus.REFUNDED, admin_id, note.strip() or None)
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return claim, order, tx.balance_after


async def reject(session: AsyncSession, claim_id: int, admin_id: int, note: str) -> tuple[WarrantyClaim, Order]:
    try:
        claim, order = await _lock_open_claim(session, claim_id)
        if not note.strip():
            raise WarrantyError("Nhập lý do từ chối để báo cho khách")
        _close(claim, ClaimStatus.REJECTED, admin_id, note.strip())
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return claim, order


async def count_open(session: AsyncSession) -> int:
    stmt = select(func.count(WarrantyClaim.id)).where(WarrantyClaim.status == ClaimStatus.OPEN)
    return (await session.execute(stmt)).scalar_one()


async def claims_of_order(session: AsyncSession, order_id: int) -> list[WarrantyClaim]:
    stmt = select(WarrantyClaim).where(WarrantyClaim.order_id == order_id).order_by(WarrantyClaim.id.desc())
    return list((await session.execute(stmt)).scalars())


__all__ = [
    "ReplaceResult",
    "WarrantyError",
    "WarrantyState",
    "activate",
    "claims_of_order",
    "compute_until",
    "count_open",
    "create_claim",
    "label",
    "open_claim_for",
    "refunded_total",
    "reject",
    "resolve_refund",
    "resolve_replace",
    "snapshot",
    "state",
    "validate",
]
