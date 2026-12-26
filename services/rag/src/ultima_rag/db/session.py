from sqlalchemy import URL
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def create_engine(url: URL) -> AsyncEngine:
    # pre_ping заменяет соединения, оборвавшиеся, например, при рестарте Postgres.
    return create_async_engine(url, pool_pre_ping=True)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # После commit объекты ещё нужны для ответа, а повторно читать их из базы незачем.
    return async_sessionmaker(engine, expire_on_commit=False)
