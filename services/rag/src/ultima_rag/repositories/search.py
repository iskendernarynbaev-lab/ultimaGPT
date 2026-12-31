from collections.abc import Collection, Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import ColumnElement, Select, Text, cast, func, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.ext.asyncio import AsyncSession

from ultima_rag.models import Chunk, ConfluenceSpace, Document


@dataclass(frozen=True, slots=True)
class FoundChunk:
    id: UUID
    title: str
    url: str
    space: str
    context: str
    content: str


class SearchRepository:
    """Поиск только по страницам одного пользователя."""

    def __init__(
        self, session: AsyncSession, user_id: UUID, index_version: str
    ) -> None:
        self._session = session
        self._scope = (Document.user_id == user_id) & (
            Document.index_version == index_version
        )

    async def count_documents(self) -> int:
        query = select(func.count()).select_from(Document).where(self._scope)
        return await self._session.scalar(query) or 0

    async def find_by_meaning(
        self, embedding: Sequence[float], limit: int
    ) -> Sequence[UUID]:
        return await self._find(
            self._ids().order_by(Chunk.embedding.op("<=>")(embedding)), limit
        )

    async def find_by_words(self, text: str, limit: int) -> Sequence[UUID]:
        words = _any_word(text)
        # 1: длинный кусок не выигрывает только за счёт длины.
        rank = func.ts_rank(Chunk.search, words, 1)
        return await self._find(
            self._ids().where(Chunk.search.op("@@")(words)).order_by(rank.desc()),
            limit,
        )

    async def get(self, ids: Collection[UUID]) -> dict[UUID, FoundChunk]:
        query = (
            select(
                Chunk.id,
                Document.title,
                Document.url,
                ConfluenceSpace.name,
                Chunk.context,
                Chunk.content,
            )
            .join(Document, Chunk.document_id == Document.id)
            .join(
                ConfluenceSpace,
                (ConfluenceSpace.user_id == Document.user_id)
                & (ConfluenceSpace.site_id == Document.site_id)
                & (ConfluenceSpace.space_id == Document.space_id),
            )
            .where(self._scope, Chunk.id.in_(ids))
        )
        found = [FoundChunk(*row) for row in await self._session.execute(query)]
        return {chunk.id: chunk for chunk in found}

    def _ids(self) -> Select[UUID]:
        return (
            select(Chunk.id)
            .join(Document, Chunk.document_id == Document.id)
            .where(self._scope)
        )

    async def _find(self, query: Select[UUID], limit: int) -> Sequence[UUID]:
        # id: при равных оценках порядок не меняется от запроса к запросу.
        query = query.order_by(Chunk.id).limit(limit)
        return (await self._session.scalars(query)).all()


def _any_word(text: str) -> ColumnElement[str]:
    """Хватит любого слова вопроса: все сразу в одном куске почти не встречаются.

    Разбор делает сам Postgres, поэтому синтаксис tsquery из вопроса не попадёт.
    """
    query = cast(func.plainto_tsquery("russian", text), Text)
    return cast(func.replace(query, "&", "|"), TSQUERY)
