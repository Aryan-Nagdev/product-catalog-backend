from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    category: str
    price: Decimal
    created_at: datetime
    updated_at: datetime


class ProductListResponse(BaseModel):
    """
    Cursor-paginated product list.

    Uses keyset pagination — no page numbers or total counts.
    Pass `next_cursor` from the previous response to fetch the next page.
    """

    items: list[ProductRead]
    page_size: int = Field(description="Number of items requested per page")
    next_cursor: str | None = Field(
        default=None,
        description="Opaque cursor for the next page. Null when there are no more results.",
    )
    has_next: bool = Field(description="True when more products exist after this page")
