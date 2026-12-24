import asyncio

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ultima_api.config import load_database_settings


async def _conversations_table_exists() -> bool:
    engine = create_async_engine(load_database_settings().url)
    async with engine.connect() as connection:
        table = await connection.scalar(
            text("SELECT to_regclass('ultima_db.conversations')::text")
        )
    await engine.dispose()
    return table is not None


def test_migrations_can_be_applied_rolled_back_and_reapplied(
    alembic_config: Config,
) -> None:
    command.upgrade(alembic_config, "head")
    assert asyncio.run(_conversations_table_exists())

    command.downgrade(alembic_config, "base")
    assert not asyncio.run(_conversations_table_exists())

    command.upgrade(alembic_config, "head")
    assert asyncio.run(_conversations_table_exists())


def test_migrations_match_models(alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")

    command.check(alembic_config)
