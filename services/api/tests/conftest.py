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
from fake_harness import FakeHarness
from fake_storage import FakeStorage
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import create_async_engine
from testcontainers.community.postgres import PostgresContainer

from ultima_api.config import load_database_settings
from ultima_api.main import create_app
from ultima_api.models import Agent, Conversation, FileDeletion
from ultima_api.services.chat import ChatService
from ultima_api.services.file_cleanup import FileCleanup

# Самая старая поддерживаемая версия: на новых то же самое работает.
POSTGRES_IMAGE = "postgres:16-alpine"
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
    key_file = tmp_path_factory.mktemp("keys") / "public.pem"
    key_file.write_bytes(
        signing_key.public_key().public_bytes(
            Encoding.PEM, PublicFormat.SubjectPublicKeyInfo
        )
    )
    with (
        PostgresContainer(POSTGRES_IMAGE) as postgres,
        pytest.MonkeyPatch.context() as environment,
    ):
        environment.setenv("POSTGRES_HOST", postgres.get_container_host_ip())
        environment.setenv("POSTGRES_PORT", str(postgres.get_exposed_port(5432)))
        environment.setenv("POSTGRES_USER", postgres.username)
        environment.setenv("POSTGRES_PASSWORD", postgres.password)
        environment.setenv("POSTGRES_DB", postgres.dbname)
        environment.setenv("S3_ACCESS_KEY", "test")
        environment.setenv("S3_SECRET_KEY", "test")
        environment.setenv("AUTH_JWT_PUBLIC_KEY_FILE", str(key_file))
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
def storage(anonymous_client: TestClient) -> FakeStorage:
    """Подменяет S3: файлы лежат в памяти."""
    fake = FakeStorage()
    state = cast("FastAPI", anonymous_client.app).state
    state.file_storage = fake
    state.file_cleanup = FileCleanup(state.session_factory, fake)
    return fake


@pytest.fixture
def harness(anonymous_client: TestClient, storage: FakeStorage) -> FakeHarness:
    """Подменяет сервис harness: настоящий в тестах не вызывается."""
    fake = FakeHarness()
    state = cast("FastAPI", anonymous_client.app).state
    state.chat_service = ChatService(
        state.session_factory, fake.client(), storage, run_timeout=timedelta(minutes=1)
    )
    return fake


async def _delete_all_rows() -> None:
    engine = create_async_engine(load_database_settings().url)
    async with engine.begin() as connection:
        await connection.execute(delete(Conversation))
        await connection.execute(delete(Agent))
        await connection.execute(delete(FileDeletion))
    await engine.dispose()
