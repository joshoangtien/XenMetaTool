"""Thống kê & báo cáo. Gom nhóm theo ngày ở Python để đúng múi giờ và chạy được trên mọi DB."""

import csv
import io
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shop.db.models import (
    DeliveryType,
    Order,
    OrderStatus,
    Payment,
    PaymentStatus,
    Product,
    StockItem,
    StockStatus,
    Transaction,
    User,
)

MAX_RANGE_DAYS = 366


def local_day_bounds(start: date, end: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """[start 00:00, end+1 00:00) theo giờ địa phương, đổi ra UTC."""
    if end < start:
        start, end = end, start
    if (end - start).days > MAX_RANGE_DAYS:
        start = end - timedelta(days=MAX_RANGE_DAYS)
    lo = datetime.combine(start, time.min, tzinfo=tz).astimezone(UTC)
    hi = datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC)
    return lo, hi


def _local_date(dt: datetime, tz: ZoneInfo) -> date:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(tz).date()


@dataclass
class DayPoint:
    day: date
    orders: int = 0
    revenue: int = 0
    topup: int = 0
    new_users: int = 0


@dataclass
class Summary:
    start: date
    end: date
    days: list[DayPoint]
    orders: int = 0
    revenue: int = 0
    discount: int = 0
    topup: int = 0
    new_users: int = 0
    cancelled: int = 0
    top_products: list[dict] = field(default_factory=list)
    by_tx_type: dict[str, int] = field(default_factory=dict)


async def summary(session: AsyncSession, start: date, end: date, tz: ZoneInfo) -> Summary:
    lo, hi = local_day_bounds(start, end, tz)
    start, end = _local_date(lo, tz), _local_date(hi - timedelta(seconds=1), tz)
    points = {start + timedelta(days=i): DayPoint(start + timedelta(days=i)) for i in range((end - start).days + 1)}
    result = Summary(start=start, end=end, days=list(points.values()))

    orders = await session.execute(
        select(Order.created_at, Order.total, Order.discount, Order.status, Order.product_name, Order.quantity).where(
            Order.created_at >= lo, Order.created_at < hi
        )
    )
    products: dict[str, dict] = defaultdict(lambda: {"name": "", "quantity": 0, "revenue": 0, "orders": 0})
    for created_at, total, discount, status, name, qty in orders.all():
        if status == OrderStatus.CANCELLED:
            result.cancelled += 1
            continue
        if status in (OrderStatus.AWAITING_PAYMENT, OrderStatus.EXPIRED):
            continue  # chưa thu tiền
        point = points.get(_local_date(created_at, tz))
        if point:
            point.orders += 1
            point.revenue += total
        result.orders += 1
        result.revenue += total
        result.discount += discount
        prod = products[name]
        prod["name"] = name
        prod["quantity"] += qty
        prod["revenue"] += total
        prod["orders"] += 1
    result.top_products = sorted(products.values(), key=lambda p: p["revenue"], reverse=True)[:10]

    payments = await session.execute(
        select(Payment.paid_at, Payment.amount).where(
            Payment.status == PaymentStatus.SUCCESS, Payment.paid_at >= lo, Payment.paid_at < hi
        )
    )
    for paid_at, amount in payments.all():
        point = points.get(_local_date(paid_at, tz))
        if point:
            point.topup += amount
        result.topup += amount

    users = await session.execute(select(User.created_at).where(User.created_at >= lo, User.created_at < hi))
    for (created_at,) in users.all():
        point = points.get(_local_date(created_at, tz))
        if point:
            point.new_users += 1
        result.new_users += 1

    by_type = await session.execute(
        select(Transaction.type, func.sum(Transaction.amount))
        .where(Transaction.created_at >= lo, Transaction.created_at < hi)
        .group_by(Transaction.type)
    )
    result.by_tx_type = {t.value: int(total or 0) for t, total in by_type.all()}
    return result


async def low_stock(session: AsyncSession, threshold: int) -> list[dict]:
    counts = (
        select(StockItem.product_id, func.count(StockItem.id).label("cnt"))
        .where(StockItem.status == StockStatus.AVAILABLE)
        .group_by(StockItem.product_id)
        .subquery()
    )
    stmt = (
        select(Product.id, Product.name, func.coalesce(counts.c.cnt, 0))
        .outerjoin(counts, counts.c.product_id == Product.id)
        .where(Product.is_active.is_(True), Product.delivery_type == DeliveryType.STOCK)
        .where(func.coalesce(counts.c.cnt, 0) <= threshold)
        .order_by(func.coalesce(counts.c.cnt, 0), Product.id)
        .limit(20)
    )
    return [{"id": pid, "name": name, "stock": int(cnt)} for pid, name, cnt in (await session.execute(stmt)).all()]


def _csv(rows: list[list], header: list[str]) -> str:
    buf = io.StringIO()
    buf.write("﻿")  # BOM để Excel đọc đúng tiếng Việt
    writer = csv.writer(buf)
    writer.writerow(header)
    writer.writerows(rows)
    return buf.getvalue()


async def orders_csv(session: AsyncSession, start: date, end: date, tz: ZoneInfo) -> str:
    lo, hi = local_day_bounds(start, end, tz)
    rows = (
        await session.execute(select(Order).where(Order.created_at >= lo, Order.created_at < hi).order_by(Order.id))
    ).scalars()
    return _csv(
        [
            [
                o.code,
                o.created_at.astimezone(tz).strftime("%Y-%m-%d %H:%M:%S"),
                o.user_id,
                o.product_name,
                o.quantity,
                o.unit_price,
                o.discount,
                o.total,
                o.coupon_code or "",
                o.status.value,
            ]
            for o in rows
        ],
        ["code", "time", "user_id", "product", "quantity", "unit_price", "discount", "total", "coupon", "status"],
    )


async def transactions_csv(session: AsyncSession, start: date, end: date, tz: ZoneInfo) -> str:
    lo, hi = local_day_bounds(start, end, tz)
    rows = (
        await session.execute(
            select(Transaction)
            .where(Transaction.created_at >= lo, Transaction.created_at < hi)
            .order_by(Transaction.id)
        )
    ).scalars()
    return _csv(
        [
            [
                t.id,
                t.created_at.astimezone(tz).strftime("%Y-%m-%d %H:%M:%S"),
                t.user_id,
                t.type.value,
                t.amount,
                t.balance_after,
                t.ref or "",
                t.note or "",
            ]
            for t in rows
        ],
        ["id", "time", "user_id", "type", "amount", "balance_after", "ref", "note"],
    )
