import asyncio
import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.url import prepare_asyncpg_url

setup_logging()
logger = logging.getLogger(__name__)


async def verify() -> None:
    settings = get_settings()
    db_url, connect_args = prepare_asyncpg_url(settings.database_url)
    engine = create_async_engine(db_url, echo=False, connect_args=connect_args)

    async with engine.connect() as conn:
        # Fetch actual parameters for realistic query plans
        logger.info("Fetching sample product cursor values...")
        
        # 1. Cursor for browse_all_with_cursor
        all_cursor_res = await conn.execute(
            text("SELECT created_at, id FROM products ORDER BY created_at DESC, id DESC OFFSET 1000 LIMIT 1")
        )
        all_row = all_cursor_res.fetchone()
        if not all_row:
            logger.warning("No products found in DB. Run seed first.")
            await engine.dispose()
            return
        all_created_at, all_id = all_row[0], all_row[1]

        # 2. Cursor for browse_category_with_cursor
        cat_cursor_res = await conn.execute(
            text("SELECT created_at, id FROM products WHERE category = 'Electronics' ORDER BY created_at DESC, id DESC OFFSET 500 LIMIT 1")
        )
        cat_row = cat_cursor_res.fetchone()
        cat_created_at, cat_id = cat_row[0], cat_row[1] if cat_row else (all_created_at, all_id)

        # 3. Get single product ID for get_by_id
        id_res = await conn.execute(text("SELECT id FROM products LIMIT 1"))
        product_id = id_res.scalar()

        queries = {
            "browse_all_first_page": (
                text("""
                    EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
                    SELECT id, name, category, price, created_at, updated_at
                    FROM products
                    ORDER BY created_at DESC, id DESC
                    LIMIT 21
                """),
                {}
            ),
            "browse_all_with_cursor": (
                text("""
                    EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
                    SELECT id, name, category, price, created_at, updated_at
                    FROM products
                    WHERE (created_at, id) < (:created_at, :id)
                    ORDER BY created_at DESC, id DESC
                    LIMIT 21
                """),
                {"created_at": all_created_at, "id": all_id}
            ),
            "browse_category_first_page": (
                text("""
                    EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
                    SELECT id, name, category, price, created_at, updated_at
                    FROM products
                    WHERE category = 'Electronics'
                    ORDER BY created_at DESC, id DESC
                    LIMIT 21
                """),
                {}
            ),
            "browse_category_with_cursor": (
                text("""
                    EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
                    SELECT id, name, category, price, created_at, updated_at
                    FROM products
                    WHERE category = 'Electronics'
                      AND (created_at, id) < (:created_at, :id)
                    ORDER BY created_at DESC, id DESC
                    LIMIT 21
                """),
                {"created_at": cat_created_at, "id": cat_id}
            ),
            "get_by_id": (
                text("""
                    EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
                    SELECT id, name, category, price, created_at, updated_at
                    FROM products
                    WHERE id = :id
                """),
                {"id": product_id}
            ),
        }

        expected_indexes = {
            "browse_all_first_page": "ix_products_created_at_id_desc",
            "browse_all_with_cursor": "ix_products_created_at_id_desc",
            "browse_category_first_page": "ix_products_category_created_at_id_desc",
            "browse_category_with_cursor": "ix_products_category_created_at_id_desc",
            "get_by_id": "products_pkey",
        }

        for name, (query_stmt, params) in queries.items():
            result = await conn.execute(query_stmt, params)
            lines = [row[0] for row in result.fetchall()]
            plan_text = "\n".join(lines)
            index_name = expected_indexes[name]
            uses_index = index_name in plan_text

            logger.info("=== %s ===", name)
            for line in lines:
                print(line)
            status = "PASS" if uses_index else "FAIL"
            print(f"\n[{status}] Expected index '{index_name}' in plan\n")
            if not uses_index:
                logger.warning("Query plan may not be using expected index for %s", name)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(verify())

