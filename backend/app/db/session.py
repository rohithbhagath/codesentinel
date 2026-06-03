import os
from typing import AsyncGenerator, Optional

from sqlalchemy.ext.asyncio import (
    create_async_engine, async_sessionmaker, AsyncSession,
)

_APP_ENV = os.getenv("APP_ENV", "production").lower()
_DEV_MODE = _APP_ENV in ("development", "dev", "test")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"postgresql+asyncpg://{os.getenv('POSTGRES_USER','codesentinel')}:"
    f"{os.getenv('POSTGRES_PASSWORD','changeme')}@"
    f"{os.getenv('POSTGRES_SERVER','localhost')}:"
    f"{os.getenv('POSTGRES_PORT','5432')}/"
    f"{os.getenv('POSTGRES_DB','codesentinel')}"
)

# Create asynchronous engine with short connect timeout so dev fails fast
engine = create_async_engine(
    DATABASE_URL,
    echo=os.getenv("APP_DEBUG", "false").lower() == "true",
    future=True,
    pool_pre_ping=True,
    # Short timeouts so no 30-second hangs in dev when Postgres is absent
    connect_args={"timeout": 3} if "asyncpg" in DATABASE_URL else {},
    pool_timeout=5,
)

# Async session factory
async_session = async_sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    class_=AsyncSession,
)


async def get_db() -> AsyncGenerator[Optional[AsyncSession], None]:
    """
    FastAPI dependency injection provider for AsyncSession.
    In dev mode (APP_ENV=development), yields None immediately without
    touching the connection pool, so endpoints never hang without Postgres.
    """
    if _DEV_MODE:
        yield None  # type: ignore[misc]
        return

    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_db() -> None:
    """Optional initialization function to test DB connectivity."""
    async with engine.begin() as conn:
        from sqlalchemy import text
        await conn.execute(text("SELECT 1"))
