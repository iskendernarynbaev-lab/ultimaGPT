"""Векторы текстов. Сервер – любой с API OpenAI, локально это Ollama."""

import logging
from collections.abc import Sequence

import httpx
from pydantic import BaseModel, ValidationError

from ultima_rag.exceptions import EmbeddingsUnavailableError
from ultima_rag.models.document import EMBEDDING_SIZE

BATCH_SIZE = 16

logger = logging.getLogger(__name__)


class _Item(BaseModel):
    index: int
    embedding: list[float]


class _Response(BaseModel):
    data: list[_Item]


class EmbeddingClient:
    def __init__(self, http: httpx.AsyncClient, *, base_url: str, model: str) -> None:
        self._http = http
        self._url = f"{base_url.rstrip('/')}/embeddings"
        self.model = model

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Векторы в том же порядке, что и тексты."""
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            vectors += await self._embed_batch(texts[start : start + BATCH_SIZE])
        return vectors

    async def _embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        payload = {"model": self.model, "input": list(texts)}
        try:
            response = await self._http.post(self._url, json=payload)
        except httpx.HTTPError as error:
            logger.warning("Embedding server is unreachable: %s", type(error).__name__)
            raise EmbeddingsUnavailableError from error
        if not response.is_success:
            # 404 – скорее всего, модель не скачана: ollama pull bge-m3.
            logger.warning(
                "Embedding model %s returned %s", self.model, response.status_code
            )
            raise EmbeddingsUnavailableError
        try:
            items = _Response.model_validate_json(response.content).data
        except ValidationError:
            logger.warning("Unexpected response from the embedding server")
            raise EmbeddingsUnavailableError from None
        vectors = [item.embedding for item in sorted(items, key=lambda i: i.index)]
        sizes = {len(vector) for vector in vectors}
        if len(vectors) != len(texts) or sizes != {EMBEDDING_SIZE}:
            logger.error(
                "Expected %s vectors of size %s, got %s of sizes %s",
                len(texts),
                EMBEDDING_SIZE,
                len(vectors),
                sizes,
            )
            raise EmbeddingsUnavailableError
        return vectors
