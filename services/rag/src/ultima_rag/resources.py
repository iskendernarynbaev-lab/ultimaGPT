from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ultima_rag.config import (
    AtlassianSettings,
    EmbeddingSettings,
    EncryptionSettings,
    load_database_settings,
)
from ultima_rag.confluence import ConfluenceClient
from ultima_rag.db.session import create_engine, create_session_factory
from ultima_rag.embeddings import EmbeddingClient
from ultima_rag.security.encryption import Cipher, load_master_key
from ultima_rag.services.access import ConfluenceAccess
from ultima_rag.services.confluence import ConfluenceService
from ultima_rag.services.search import SearchService
from ultima_rag.services.sync import SyncService

ATLASSIAN_TIMEOUT_SECONDS = 20


@dataclass
class Resources:
    """Соединения и клиенты. Одни и те же нужны API и воркеру."""

    session_factory: async_sessionmaker[AsyncSession]
    cipher: Cipher
    confluence: ConfluenceClient | None
    embeddings: EmbeddingClient

    def create_confluence_service(self) -> ConfluenceService:
        return ConfluenceService(self.session_factory, self._create_access())

    def create_search_service(self) -> SearchService:
        return SearchService(self.session_factory, self.embeddings)

    def create_sync_service(self) -> SyncService:
        return SyncService(self.session_factory, self._create_access(), self.embeddings)

    def _create_access(self) -> ConfluenceAccess:
        return ConfluenceAccess(self.session_factory, self.cipher, self.confluence)


@asynccontextmanager
async def open_resources(*, embedding_timeout: float) -> AsyncGenerator[Resources]:
    cipher = Cipher(load_master_key(EncryptionSettings().master_key_file))
    engine = create_engine(load_database_settings().url)
    embedding_settings = EmbeddingSettings()
    try:
        async with (
            httpx.AsyncClient(timeout=ATLASSIAN_TIMEOUT_SECONDS) as atlassian,
            # trust_env=False: тексты страниц не должны уйти через чужой прокси.
            httpx.AsyncClient(timeout=embedding_timeout, trust_env=False) as local,
        ):
            yield Resources(
                session_factory=create_session_factory(engine),
                cipher=cipher,
                confluence=_create_confluence(atlassian, AtlassianSettings()),
                embeddings=EmbeddingClient(
                    local,
                    base_url=embedding_settings.base_url,
                    model=embedding_settings.model,
                ),
            )
    finally:
        await engine.dispose()


def _create_confluence(
    http: httpx.AsyncClient, settings: AtlassianSettings
) -> ConfluenceClient | None:
    if not settings.client_id:
        return None
    return ConfluenceClient(
        http,
        client_id=settings.client_id,
        client_secret=settings.client_secret.get_secret_value(),
    )
