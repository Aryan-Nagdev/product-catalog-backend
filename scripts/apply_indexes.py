"""
Apply keyset-pagination indexes to an existing database.

Run after upgrading from offset pagination:
    python -m scripts.apply_indexes

Safe to re-run — drops legacy indexes before creating the new ones.
"""

import asyncio
import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.url import prepare_asyncpg_url

setup_logging()
logger = logging.getLogger(__name__)

LEGACY_INDEXES = (
    "ix_products_category",
    "ix_products_created_at",
    "ix_products_category_created_at",
)

NEW_INDEXES = (
    """
    CREATE INDEX IF NOT EXISTS ix_products_created_at_id_desc
    ON products (created_at DESC, id DESC)
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_products_category_created_at_id_desc
    ON products (category, created_at DESC, id DESC)
    """,
)


async def apply_indexes() -> None:
    settings = get_settings()
    db_url, connect_args = prepare_asyncpg_url(settings.database_url)
    engine = create_async_engine(db_url, echo=False, connect_args=connect_args)

    async with engine.begin() as conn:
        for name in LEGACY_INDEXES:
            await conn.execute(text(f"DROP INDEX IF EXISTS {name}"))
            logger.info("Dropped legacy index (if existed): %s", name)

        for ddl in NEW_INDEXES:
            await conn.execute(text(ddl))
            logger.info("Ensured index exists")

    await engine.dispose()
    logger.info("Index migration complete.")


if __name__ == "__main__":
    asyncio.run(apply_indexes())
