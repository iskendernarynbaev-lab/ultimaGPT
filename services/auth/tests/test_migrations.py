import asyncio

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ultima_auth.config import load_database_settings


async def _users_table_exists() -> bool:
    engine = create_async_engine(load_database_settings().url)
    async with engine.connect() as connection:
        table = await connection.scalar(
            text("SELECT to_regclass('ultima_auth.users')::text")
        )
    await engine.dispose()
    return table is not None


def test_migrations_can_be_applied_rolled_back_and_reapplied(
    alembic_config: Config,
) -> None:
    command.upgrade(alembic_config, "head")
    assert asyncio.run(_users_table_exists())

    command.downgrade(alembic_config, "base")
    assert not asyncio.run(_users_table_exists())

    command.upgrade(alembic_config, "head")
    assert asyncio.run(_users_table_exists())


async def _execute(statement: str) -> str | None:
    engine = create_async_engine(load_database_settings().url)
    async with engine.begin() as connection:
        result = await connection.scalar(text(statement))
    await engine.dispose()
    return result


def test_rollback_keeps_users_without_password(alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")
    asyncio.run(
        _execute(
            "INSERT INTO ultima_auth.users (email, google_subject, role)"
            " VALUES ('google@example.com', 'google-1', 'user') RETURNING email"
        )
    )

    command.downgrade(alembic_config, "f6410ebc3766")

    password_hash = asyncio.run(
        _execute("DELETE FROM ultima_auth.users RETURNING password_hash")
    )
    assert password_hash is not None
    assert password_hash.startswith("$argon2id$")
    command.upgrade(alembic_config, "head")


def test_migrations_match_models(alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")

    command.check(alembic_config)
