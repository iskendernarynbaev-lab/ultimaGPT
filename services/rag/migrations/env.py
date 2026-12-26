import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from sqlalchemy.schema import CreateSchema

from ultima_rag.config import load_database_settings
from ultima_rag.db.base import DB_SCHEMA
from ultima_rag.models import ConfluenceConnection

target_metadata = ConfluenceConnection.metadata


def run_migrations(connection: Connection) -> None:
    # Alembic хранит свою таблицу версий в этой же схеме, поэтому схема
    # должна существовать до первой миграции.
    connection.execute(CreateSchema(DB_SCHEMA, if_not_exists=True))
    connection.commit()

    # Сравниваем модели только с нашей схемой, чужие таблицы не трогаем.
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        version_table_schema=DB_SCHEMA,
        include_schemas=True,
        include_name=lambda name, type_, _: type_ != "schema" or name == DB_SCHEMA,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run() -> None:
    engine = create_async_engine(load_database_settings().url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Offline mode (--sql) is not supported: run against a database")

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)

asyncio.run(run())
