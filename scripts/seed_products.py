"""
Bulk seed ~200,000 products using batched INSERT (not row-by-row).

Run: python -m scripts.seed_products
"""

import asyncio
import logging
import random
import time
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.url import prepare_asyncpg_url
from app.models.product import Product

setup_logging()
logger = logging.getLogger(__name__)

TOTAL_PRODUCTS = 200_000
BATCH_SIZE = 5_000

CATEGORIES = [
    "Electronics",
    "Clothing",
    "Home & Garden",
    "Sports",
    "Books",
    "Toys",
    "Beauty",
    "Automotive",
    "Food & Beverage",
    "Health",
]

ADJECTIVES = [
    "Premium",
    "Classic",
    "Modern",
    "Compact",
    "Deluxe",
    "Essential",
    "Pro",
    "Ultra",
    "Smart",
    "Eco",
]

NOUNS = [
    "Widget",
    "Gadget",
    "Kit",
    "Bundle",
    "Set",
    "Pack",
    "Tool",
    "Device",
    "Accessory",
    "Collection",
]


def _generate_batch(batch_index: int, batch_size: int) -> list[dict]:
    rows: list[dict] = []
    start = batch_index * batch_size

    for i in range(batch_size):
        product_num = start + i + 1
        category = CATEGORIES[product_num % len(CATEGORIES)]
        adjective = ADJECTIVES[(product_num // 7) % len(ADJECTIVES)]
        noun = NOUNS[(product_num // 13) % len(NOUNS)]
        name = f"{adjective} {noun} #{product_num}"
        price = Decimal(str(round(random.uniform(4.99, 999.99), 2)))

        rows.append(
            {
                "id": uuid4(),
                "name": name,
                "category": category,
                "price": price,
            }
        )

    return rows


async def seed_products() -> None:
    settings = get_settings()
    db_url, connect_args = prepare_asyncpg_url(settings.database_url)
    engine = create_async_engine(db_url, echo=False, connect_args=connect_args)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as session:
        existing = (
            await session.execute(select(func.count()).select_from(Product))
        ).scalar_one()

        if existing >= TOTAL_PRODUCTS:
            logger.info(
                "Database already has %s products (target: %s). Skipping seed.",
                existing,
                TOTAL_PRODUCTS,
            )
            await engine.dispose()
            return

        if existing > 0:
            logger.warning(
                "Found %s existing products. Seeding remaining up to %s.",
                existing,
                TOTAL_PRODUCTS,
            )
            to_insert = TOTAL_PRODUCTS - existing
        else:
            to_insert = TOTAL_PRODUCTS

        logger.info("Seeding %s products in batches of %s...", to_insert, BATCH_SIZE)
        start_time = time.perf_counter()
        inserted = 0
        batch_index = existing // BATCH_SIZE

        while inserted < to_insert:
            current_batch_size = min(BATCH_SIZE, to_insert - inserted)
            rows = _generate_batch(batch_index, current_batch_size)
            await session.execute(insert(Product), rows)
            await session.commit()
            inserted += current_batch_size
            batch_index += 1

            if inserted % 50_000 == 0 or inserted == to_insert:
                logger.info("Inserted %s / %s products", inserted, to_insert)

        final_count = (
            await session.execute(select(func.count()).select_from(Product))
        ).scalar_one()
        elapsed = time.perf_counter() - start_time
        logger.info(
            "Seed complete: %s total products in database (%.2f seconds).",
            final_count,
            elapsed,
        )

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed_products())
