import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.product import ProductListResponse, ProductRead
from app.services.product_service import ProductService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/products", tags=["products"])
settings = get_settings()


def get_product_service(db: AsyncSession = Depends(get_db)) -> ProductService:
    return ProductService(db)


@router.get(
    "",
    response_model=ProductListResponse,
    summary="Browse products (cursor pagination)",
    description="""
Browse the product catalog using **keyset (cursor) pagination**.

### Why cursor pagination?
When ~50 products are inserted or updated during browsing, offset-based pagination
can skip or repeat rows. Cursor pagination anchors each page to the last seen
`(created_at, id)` pair, guaranteeing no duplicates and no missed rows within
a browse session.

### How to use
1. First request: omit `cursor`.
2. Next pages: pass `next_cursor` from the previous response as `cursor`.
3. Stop when `has_next` is `false`.

Sort order is fixed: `created_at DESC, id DESC` (newest first).
Updates to product fields do not change position; only `created_at` and `id` define order.
""",
)
async def browse_products(
    category: str | None = Query(
        default=None,
        min_length=1,
        max_length=100,
        description="Filter products by category",
        examples=["Electronics"],
    ),
    cursor: str | None = Query(
        default=None,
        description="Opaque cursor from a previous response (`next_cursor`). Omit for the first page.",
    ),
    page_size: int = Query(
        default=settings.default_page_size,
        ge=1,
        le=settings.max_page_size,
        description="Number of items per page",
    ),
    service: ProductService = Depends(get_product_service),
) -> ProductListResponse:
    logger.info(
        "Browse products",
        extra={"category": category, "has_cursor": cursor is not None, "page_size": page_size},
    )
    return await service.browse_products(
        category=category,
        cursor_token=cursor,
        page_size=page_size,
    )


@router.get(
    "/{product_id}",
    response_model=ProductRead,
    summary="Get product by ID",
)
async def get_product(
    product_id: UUID,
    service: ProductService = Depends(get_product_service),
) -> ProductRead:
    product = await service.get_product(product_id)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with id '{product_id}' not found.",
        )
    return product
