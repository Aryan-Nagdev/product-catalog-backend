from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Index, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Product(Base):
    __tablename__ = "products"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        # Keyset pagination without category filter:
        # WHERE (created_at, id) < ($cursor) ORDER BY created_at DESC, id DESC
        Index(
            "ix_products_created_at_id_desc",
            created_at.desc(),
            id.desc(),
        ),
        # Keyset pagination with category filter:
        # WHERE category = $cat AND (created_at, id) < ($cursor) ORDER BY created_at DESC, id DESC
        Index(
            "ix_products_category_created_at_id_desc",
            "category",
            created_at.desc(),
            id.desc(),
        ),
    )
