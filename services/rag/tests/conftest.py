import asyncio
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast
from uuid import UUID, uuid4

import jwt
import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fake_atlassian import FakeAtlassian
from fake_embeddings import FakeEmbeddings
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import create_async_engine
from testcontainers.community.postgres import PostgresContainer

from ultima_rag.config import load_database_settings
from ultima_rag.main import create_app
from ultima_rag.models import ConfluenceConnection
from ultima_rag.resources import Resources
from ultima_rag.security.encryption import generate_master_key

# Самая старая поддерживаемая версия: на новых то же самое работает.
POSTGRES_IMAGE = "pgvector/pgvector:pg16"
ALEMBIC_INI = Path(__file__).parents[1] / "alembic.ini"

type Authorize = Callable[[UUID], dict[str, str]]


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
        environment.setenv("RAG_MASTER_KEY_FILE", str(keys / "master.key"))
        # Настройки из .env разработчика не должны влиять на тесты.
        environment.setenv("ATLASSIAN_CLIENT_ID", "")
        environment.setenv("ATLASSIAN_CLIENT_SECRET", "")
        yield Config(ALEMBIC_INI)


@pytest.fixture
def migrated_database(alembic_config: Config) -> Iterator[None]:
    command.upgrade(alembic_config, "head")
    yield
    asyncio.run(_delete_all_rows())


@pytest.fixture
def authorize(signing_key: Ed25519PrivateKey) -> Authorize:
    """Заголовки с таким же токеном, какой выпускает сервис auth."""

    def build_headers(user_id: UUID) -> dict[str, str]:
        claims = {
            "iss": "ultima-auth",
            "aud": "ultima",
            "sub": str(user_id),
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
    anonymous_client.headers.update(authorize(uuid4()))
    return anonymous_client


@pytest.fixture
def atlassian(anonymous_client: TestClient) -> FakeAtlassian:
    """Подменяет сеть до Atlassian: настоящий в тестах не вызывается."""
    fake = FakeAtlassian()
    cast("FastAPI", anonymous_client.app).state.resources.confluence = fake.client()
    return fake


@pytest.fixture
def embeddings(anonymous_client: TestClient) -> FakeEmbeddings:
    """Подменяет модель эмбеддингов."""
    fake = FakeEmbeddings()
    cast("FastAPI", anonymous_client.app).state.resources.embeddings = fake.client()
    return fake


@pytest.fixture
def sync(
    anonymous_client: TestClient, atlassian: FakeAtlassian, embeddings: FakeEmbeddings
) -> Callable[[], bool]:
    """Один шаг воркера: загрузить раздел из очереди."""

    def run() -> bool:
        resources: Resources = cast("FastAPI", anonymous_client.app).state.resources
        portal = anonymous_client.portal
        assert portal is not None
        return portal.call(resources.create_sync_service().sync_next)

    return run


async def _delete_all_rows() -> None:
    engine = create_async_engine(load_database_settings().url)
    async with engine.begin() as connection:
        await connection.execute(delete(ConfluenceConnection))
    await engine.dispose()
