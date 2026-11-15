from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.modules.shop.db.models import Category, Product, StockItem, StockStatus


class CatalogRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # --- Categories ---
    async def list_categories(self, *, active_only: bool = True) -> list[Category]:
        stmt = select(Category).order_by(Category.sort_order, Category.id)
        if active_only:
            stmt = stmt.where(Category.is_active.is_(True))
        return list((await self.session.execute(stmt)).scalars())

    async def get_category(self, category_id: int) -> Category | None:
        return await self.session.get(Category, category_id)

    # --- Products ---
    async def list_products(self, category_id: int | None, *, active_only: bool = True) -> list[Product]:
        """Sản phẩm của 1 danh mục (category_id=None: sản phẩm không danh mục). Sản phẩm ghim xếp trước."""
        cond = Product.category_id.is_(None) if category_id is None else Product.category_id == category_id
        stmt = select(Product).where(cond).order_by(Product.is_pinned.desc(), Product.sort_order, Product.id)
        if active_only:
            stmt = stmt.where(Product.is_active.is_(True))
        return list((await self.session.execute(stmt)).scalars())

    async def list_pinned(self) -> list[Product]:
        """Sản phẩm ghim đang bán (bỏ qua sản phẩm thuộc danh mục đang ẩn)."""
        stmt = (
            select(Product)
            .outerjoin(Category, Category.id == Product.category_id)
            .where(Product.is_pinned.is_(True), Product.is_active.is_(True))
            .where(or_(Product.category_id.is_(None), Category.is_active.is_(True)))
            .order_by(Product.sort_order, Product.id)
        )
        return list((await self.session.execute(stmt)).unique().scalars())

    async def get_product(self, product_id: int, *, for_update: bool = False) -> Product | None:
        # Luôn query (không dùng session.get) để chắc chắn category được nạp kèm — tránh lazy-load trong async.
        stmt = (
            select(Product)
            .options(joinedload(Product.category))
            .where(Product.id == product_id)
            .execution_options(populate_existing=True)
        )
        if for_update:
            stmt = stmt.with_for_update(of=Product)
        return (await self.session.execute(stmt)).unique().scalar_one_or_none()

    # --- Stock ---
    async def stock_count(self, product_id: int) -> int:
        stmt = select(func.count(StockItem.id)).where(
            StockItem.product_id == product_id, StockItem.status == StockStatus.AVAILABLE
        )
        return (await self.session.execute(stmt)).scalar_one()

    async def stock_counts(self, product_ids: list[int]) -> dict[int, int]:
        if not product_ids:
            return {}
        stmt = (
            select(StockItem.product_id, func.count(StockItem.id))
            .where(StockItem.product_id.in_(product_ids), StockItem.status == StockStatus.AVAILABLE)
            .group_by(StockItem.product_id)
        )
        counts = {pid: 0 for pid in product_ids}
        counts.update({pid: cnt for pid, cnt in (await self.session.execute(stmt)).all()})
        return counts

    async def lock_available_stock(self, product_id: int, quantity: int) -> list[StockItem]:
        """Khóa `quantity` item còn hàng. SKIP LOCKED để các đơn song song không chờ/không lấy trùng."""
        stmt = (
            select(StockItem)
            .where(StockItem.product_id == product_id, StockItem.status == StockStatus.AVAILABLE)
            .order_by(StockItem.id)
            .limit(quantity)
            .with_for_update(skip_locked=True)
        )
        return list((await self.session.execute(stmt)).scalars())

    async def add_stock(self, product_id: int, contents: list[str]) -> int:
        self.session.add_all(StockItem(product_id=product_id, content=c) for c in contents)
        await self.session.flush()
        return len(contents)

    async def sold_items_of_order(self, order_id: int) -> list[StockItem]:
        stmt = (
            select(StockItem)
            .where(StockItem.order_id == order_id, StockItem.status == StockStatus.SOLD)
            .order_by(StockItem.id)
        )
        return list((await self.session.execute(stmt)).scalars())

    async def clear_available_stock(self, product_id: int) -> int:
        stmt = delete(StockItem).where(StockItem.product_id == product_id, StockItem.status == StockStatus.AVAILABLE)
        return (await self.session.execute(stmt)).rowcount
