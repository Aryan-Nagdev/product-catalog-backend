"""
Prove cursor pagination stability while rows are inserted concurrently.

Simulates the assignment scenario: user browses page-by-page while ~50 new
products are inserted. Compares cursor vs offset behavior.

Usage:
    python -m scripts.test_cursor_stability
"""

import asyncio
import logging
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import func, insert, select, text, tuple_
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.pagination import ProductCursor
from app.db.url import prepare_asyncpg_url
from app.models.product import Product

setup_logging()
logger = logging.getLogger(__name__)

PAGE_SIZE = 20
INSERT_DURING_BROWSE = 50


async def _offset_page(session: AsyncSession, page: int) -> list:
    stmt = (
        select(Product.id)
        .order_by(Product.created_at.desc(), Product.id.desc())
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
    )
    result = await session.execute(stmt)
    return [row[0] for row in result.fetchall()]


async def _cursor_page(
    session: AsyncSession,
    cursor: ProductCursor | None,
) -> tuple[list, ProductCursor | None]:
    stmt = select(Product)
    if cursor is not None:
        stmt = stmt.where(
            tuple_(Product.created_at, Product.id)
            < tuple_(cursor.created_at, cursor.id)
        )
    stmt = stmt.order_by(Product.created_at.desc(), Product.id.desc()).limit(PAGE_SIZE + 1)
    result = await session.execute(stmt)
    rows = list(result.scalars().all())

    has_next = len(rows) > PAGE_SIZE
    page_rows = rows[:PAGE_SIZE]
    next_cursor = None
    if has_next and page_rows:
        last = page_rows[-1]
        next_cursor = ProductCursor(created_at=last.created_at, id=last.id, category=None)
    return [r.id for r in page_rows], next_cursor


async def _insert_batch(session: AsyncSession, count: int) -> None:
    rows = [
        {
            "id": uuid4(),
            "name": f"Live Insert #{i}",
            "category": "Electronics",
            "price": Decimal("99.99"),
        }
        for i in range(count)
    ]
    await session.execute(insert(Product), rows)
    await session.commit()


async def run_test() -> None:
    settings = get_settings()
    db_url, connect_args = prepare_asyncpg_url(settings.database_url)
    engine = create_async_engine(db_url, echo=False, connect_args=connect_args)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as session:
        baseline = (
            await session.execute(select(func.count()).select_from(Product))
        ).scalar_one()
        logger.info("Baseline product count: %s", baseline)

        # --- Offset pagination under concurrent inserts ---
        offset_ids: list = []
        for page in range(1, 4):
            if page == 2:
                await _insert_batch(session, INSERT_DURING_BROWSE)
                logger.info("Inserted %s products during offset browse (page 2)", INSERT_DURING_BROWSE)
            offset_ids.extend(await _offset_page(session, page))

        offset_dupes = len(offset_ids) - len(set(offset_ids))
        logger.info("Offset pagination: %s IDs collected, %s duplicates", len(offset_ids), offset_dupes)

        # --- Cursor pagination under concurrent inserts ---
        cursor_ids: list = []
        cursor: ProductCursor | None = None
        page_num = 0
        while page_num < 3:
            page_num += 1
            if page_num == 2:
                await _insert_batch(session, INSERT_DURING_BROWSE)
                logger.info("Inserted %s products during cursor browse (page 2)", INSERT_DURING_BROWSE)
            page_ids, cursor = await _cursor_page(session, cursor)
            cursor_ids.extend(page_ids)
            if cursor is None:
                break

        cursor_dupes = len(cursor_ids) - len(set(cursor_ids))
        logger.info("Cursor pagination: %s IDs collected, %s duplicates", len(cursor_ids), cursor_dupes)

        print("\n=== RESULTS ===")
        print(f"Offset duplicates : {offset_dupes}  (expected: >0 under concurrent inserts)")
        print(f"Cursor duplicates : {cursor_dupes}  (expected: 0)")
        if cursor_dupes == 0:
            print("Cursor pagination: PASS — no duplicate products")
        else:
            print("Cursor pagination: FAIL")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run_test())
