import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from helpers import PASSWORD, login_headers
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import create_async_engine
from testcontainers.community.postgres import PostgresContainer

from ultima_auth.cli import create_admin
from ultima_auth.config import load_database_settings
from ultima_auth.main import create_app
from ultima_auth.models import Role, User
from ultima_auth.schemas.user import UserCreate
from ultima_auth.security.keys import generate_private_key

# Самая старая поддерживаемая версия: на новых то же самое работает.
POSTGRES_IMAGE = "postgres:16-alpine"
ALEMBIC_INI = Path(__file__).parents[1] / "alembic.ini"


@pytest.fixture(scope="session")
def alembic_config(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Config]:
    """Временный Postgres: тесты не касаются базы для разработки."""
    key_file = tmp_path_factory.mktemp("keys") / "private.pem"
    generate_private_key(key_file)
    with (
        PostgresContainer(POSTGRES_IMAGE) as postgres,
        pytest.MonkeyPatch.context() as environment,
    ):
        environment.setenv("POSTGRES_HOST", postgres.get_container_host_ip())
        environment.setenv("POSTGRES_PORT", str(postgres.get_exposed_port(5432)))
        environment.setenv("POSTGRES_USER", postgres.username)
        environment.setenv("POSTGRES_PASSWORD", postgres.password)
        environment.setenv("POSTGRES_DB", postgres.dbname)
        environment.setenv("AUTH_JWT_PRIVATE_KEY_FILE", str(key_file))
        yield Config(ALEMBIC_INI)


@pytest.fixture
def migrated_database(alembic_config: Config) -> Iterator[None]:
    command.upgrade(alembic_config, "head")
    yield
    asyncio.run(_delete_all_rows())


@pytest.fixture
def client(migrated_database: None) -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def admin_headers(client: TestClient) -> dict[str, str]:
    admin = UserCreate.model_validate(
        {"email": "admin@example.com", "password": PASSWORD, "role": Role.ADMIN}
    )
    asyncio.run(create_admin(admin))
    return login_headers(client, "admin@example.com")


async def _delete_all_rows() -> None:
    engine = create_async_engine(load_database_settings().url)
    async with engine.begin() as connection:
        await connection.execute(delete(User))
    await engine.dispose()
