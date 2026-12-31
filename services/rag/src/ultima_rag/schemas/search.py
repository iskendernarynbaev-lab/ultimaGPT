from typing import Annotated

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: Annotated[str, Field(min_length=1, max_length=1000)]
    limit: Annotated[int, Field(ge=1, le=20)] = 6


class ChunkResponse(BaseModel):
    title: str
    url: str
    space: str
    # Название страницы и заголовки над этим куском.
    context: str
    content: str


class SearchResponse(BaseModel):
    # Сколько страниц у пользователя в индексе.
    documents: int
    chunks: list[ChunkResponse]
