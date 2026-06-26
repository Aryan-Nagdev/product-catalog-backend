"""
Create database tables from SQLAlchemy models.
Run once before seeding: python -m scripts.init_db
"""

import asyncio
import logging

from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.base import Base
from app.db.url import prepare_asyncpg_url
from app.models import product  # noqa: F401 — registers Product model

setup_logging()
logger = logging.getLogger(__name__)


async def init_db() -> None:
    settings = get_settings()
    db_url, connect_args = prepare_asyncpg_url(settings.database_url)
    engine = create_async_engine(db_url, echo=False, connect_args=connect_args)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await engine.dispose()
    logger.info("Database tables created successfully.")


if __name__ == "__main__":
    asyncio.run(init_db())
