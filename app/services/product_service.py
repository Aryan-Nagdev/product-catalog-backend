from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import ProductCursor, decode_cursor, encode_cursor
from app.repositories.product_repository import ProductRepository
from app.schemas.product import ProductListResponse, ProductRead


class ProductService:
    def __init__(self, session: AsyncSession) -> None:
        self.repository = ProductRepository(session)

    async def browse_products(
        self,
        *,
        category: str | None,
        cursor_token: str | None,
        page_size: int,
    ) -> ProductListResponse:
        cursor: ProductCursor | None = None
        if cursor_token is not None:
            try:
                cursor = decode_cursor(cursor_token)
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=str(exc),
                ) from exc

            if cursor.category != category:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        "Cursor was issued for a different category filter. "
                        "Start a new browse session without a cursor."
                    ),
                )

        rows = await self.repository.list_products_keyset(
            category=category,
            cursor=cursor,
            limit=page_size,
        )

        has_next = len(rows) > page_size
        items = rows[:page_size]

        next_cursor: str | None = None
        if has_next and items:
            last = items[-1]
            next_cursor = encode_cursor(
                ProductCursor(
                    created_at=last.created_at,
                    id=last.id,
                    category=category,
                )
            )

        return ProductListResponse(
            items=[ProductRead.model_validate(p) for p in items],
            page_size=page_size,
            next_cursor=next_cursor,
            has_next=has_next,
        )

    async def get_product(self, product_id: UUID) -> ProductRead | None:
        product = await self.repository.get_by_id(product_id)
        if product is None:
            return None
        return ProductRead.model_validate(product)
