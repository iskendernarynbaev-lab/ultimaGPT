import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol, cast
from uuid import UUID, uuid4

import jwt
import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fake_providers import FakeProviders
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import create_async_engine
from testcontainers.community.postgres import PostgresContainer

from ultima_harness.config import load_database_settings
from ultima_harness.main import create_app
from ultima_harness.models import ProviderKey
from ultima_harness.security.encryption import generate_master_key

# Самая старая поддерживаемая версия: на новых то же самое работает.
POSTGRES_IMAGE = "postgres:16-alpine"
ALEMBIC_INI = Path(__file__).parents[1] / "alembic.ini"


class Authorize(Protocol):
    def __call__(self, user_id: UUID, role: str = "user") -> dict[str, str]: ...


@pytest.fixture(scope="session")
def signing_key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


@pytest.fixture(scope="session")
def alembic_config(
    signing_key: Ed25519PrivateKey, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Config]:
    """Временный Postgres: тесты не касаются базы для разработки."""
    keys = tmp_path_factory.mktemp("keys")
    (keys / "public.pem").write_bytes(
        signing_key.public_key().public_bytes(
            Encoding.PEM, PublicFormat.SubjectPublicKeyInfo
        )
    )
    generate_master_key(keys / "master.key")
    with (
        PostgresContainer(POSTGRES_IMAGE) as postgres,
        pytest.MonkeyPatch.context() as environment,
    ):
        environment.setenv("POSTGRES_HOST", postgres.get_container_host_ip())
        environment.setenv("POSTGRES_PORT", str(postgres.get_exposed_port(5432)))
        environment.setenv("POSTGRES_USER", postgres.username)
        environment.setenv("POSTGRES_PASSWORD", postgres.password)
        environment.setenv("POSTGRES_DB", postgres.dbname)
        environment.setenv("AUTH_JWT_PUBLIC_KEY_FILE", str(keys / "public.pem"))
        environment.setenv("HARNESS_MASTER_KEY_FILE", str(keys / "master.key"))
        yield Config(ALEMBIC_INI)


@pytest.fixture
def migrated_database(alembic_config: Config) -> Iterator[None]:
    command.upgrade(alembic_config, "head")
    yield
    asyncio.run(_delete_all_rows())


@pytest.fixture
def authorize(signing_key: Ed25519PrivateKey) -> Authorize:
    """Заголовки с таким же токеном, какой выпускает сервис auth."""

    def build_headers(user_id: UUID, role: str = "user") -> dict[str, str]:
        claims = {
            "iss": "ultima-auth",
            "aud": "ultima",
            "sub": str(user_id),
            "role": role,
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        }
        token = jwt.encode(claims, signing_key, algorithm="EdDSA")
        return {"Authorization": f"Bearer {token}"}

    return build_headers


@pytest.fixture
def anonymous_client(migrated_database: None) -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def client(anonymous_client: TestClient, authorize: Authorize) -> TestClient:
    """Клиент, вошедший как один и тот же пользователь."""
    # Папка из .env разработчика не должна попадать в тесты.
    cast("FastAPI", anonymous_client.app).state.workspace = None
    anonymous_client.headers.update(authorize(uuid4()))
    return anonymous_client


@pytest.fixture
def providers(anonymous_client: TestClient) -> FakeProviders:
    """Подменяет сеть до провайдеров: настоящие в тестах не вызываются."""
    fake = FakeProviders()
    cast("FastAPI", anonymous_client.app).state.model_factory = fake.factory()
    return fake


async def _delete_all_rows() -> None:
    engine = create_async_engine(load_database_settings().url)
    async with engine.begin() as connection:
        await connection.execute(delete(ProviderKey))
    await engine.dispose()
