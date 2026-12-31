"""Клиент сервиса rag: поиск по документам пользователя."""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx
from pydantic import BaseModel, ValidationError

# Меньше, чем срок самого инструмента: модель должна получить понятную ошибку.
TIMEOUT_SECONDS = 25

logger = logging.getLogger(__name__)


class RagError(Exception):
    """Поиск не ответил или ответил не то."""


class FoundChunk(BaseModel):
    title: str
    url: str
    space: str
    context: str
    content: str


class SearchResult(BaseModel):
    # Сколько страниц у пользователя в индексе.
    documents: int
    chunks: list[FoundChunk]


class RagClient:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def search(self, query: str, access_token: str) -> SearchResult:
        try:
            response = await self._http.post(
                "/search",
                json={"query": query},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            response.raise_for_status()
            return SearchResult.model_validate_json(response.content)
        except httpx.HTTPStatusError as error:
            raise RagError(f"Expected 200, got {error.response.status_code}") from error
        except httpx.HTTPError as error:
            raise RagError(f"Request failed: {type(error).__name__}") from error
        except ValidationError:
            # Без from: в тексте ошибки Pydantic есть содержимое страниц.
            raise RagError("Unexpected response") from None


@asynccontextmanager
async def open_rag_client(base_url: str) -> AsyncGenerator[RagClient]:
    # trust_env=False: токен пользователя не должен уйти через прокси из окружения.
    async with httpx.AsyncClient(
        base_url=base_url, timeout=TIMEOUT_SECONDS, trust_env=False
    ) as http:
        yield RagClient(http)
