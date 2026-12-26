from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import (AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine)
from sqlalchemy.pool import NullPool
from app.config import get_settings

@lru_cache
def get_engine() -> AsyncEngine:
    settings = get_settings()
    db_url = settings.supabase_db_url.get_secret_value()
    if not db_url:
        raise RuntimeError("SUPABASE_DB_URL is not set")
    return create_async_engine(
        db_url,
        poolclass=NullPool,
        connect_args={
            "statement_cache_size": 0,
            "server_settings": {"application_name": settings.app_name},
        },
    )

@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)

async def get_session() -> AsyncIterator[AsyncSession]:
    async with get_session_factory()() as session:
        yield session
