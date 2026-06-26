from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import ProductCursor
from app.models.product import Product


class ProductRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_products_keyset(
        self,
        *,
        category: str | None,
        cursor: ProductCursor | None,
        limit: int,
    ) -> list[Product]:
        """
        Keyset (cursor) pagination ordered by (created_at DESC, id DESC).

        Fetches limit + 1 rows so the service layer can detect has_next
        without a separate COUNT query.
        """
        stmt = select(Product)

        if category is not None:
            stmt = stmt.where(Product.category == category)

        if cursor is not None:
            stmt = stmt.where(
                tuple_(Product.created_at, Product.id)
                < tuple_(cursor.created_at, cursor.id)
            )

        stmt = (
            stmt.order_by(Product.created_at.desc(), Product.id.desc())
            .limit(limit + 1)
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(self, product_id: UUID) -> Product | None:
        stmt = select(Product).where(Product.id == product_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
