import logging
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ultima_rag.embeddings import EmbeddingClient
from ultima_rag.exceptions import EmbeddingsUnavailableError
from ultima_rag.indexing.version import get_index_version
from ultima_rag.repositories.search import FoundChunk, SearchRepository

logger = logging.getLogger(__name__)

# Сколько кандидатов даёт каждый способ поиска.
CANDIDATES = 20
# Обычное значение для Reciprocal Rank Fusion: сглаживает разрыв между местами.
RRF_K = 60
# Подобрано на evals/: с равным весом поиск по словам портит порядок.
WORDS_WEIGHT = 0.3


@dataclass(frozen=True, slots=True)
class SearchResult:
    # Сколько страниц у пользователя вообще: ноль и «не нашлось» – разные ответы.
    documents: int
    chunks: list[FoundChunk]


class SearchService:
    """Поиск по смыслу и по словам одновременно.

    Векторы понимают перефразирование, но путают точные названия и коды.
    Поиск по словам – наоборот.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        embeddings: EmbeddingClient,
    ) -> None:
        self._session_factory = session_factory
        self._embeddings = embeddings
        self._index_version = get_index_version(embeddings.model)

    async def search(self, user_id: UUID, text: str, limit: int) -> SearchResult:
        embedding = await self._embed(text)
        async with self._session_factory() as session:
            repository = SearchRepository(session, user_id, self._index_version)
            documents = await repository.count_documents()
            if not documents:
                return SearchResult(0, [])
            by_words = await repository.find_by_words(text, CANDIDATES)
            by_meaning: Sequence[UUID] = []
            if embedding is not None:
                by_meaning = await repository.find_by_meaning(embedding, CANDIDATES)
            best = merge_rankings(by_meaning, by_words)[:limit]
            found = await repository.get(best)
        # Кусок мог исчезнуть между запросами: страницу как раз обновили.
        chunks = [found[chunk_id] for chunk_id in best if chunk_id in found]
        return SearchResult(documents, chunks)

    async def _embed(self, text: str) -> list[float] | None:
        try:
            return (await self._embeddings.embed([text]))[0]
        except EmbeddingsUnavailableError:
            # Поиск по словам хуже, но лучше, чем ничего.
            logger.warning("Searching by words only")
            return None


def merge_rankings(
    by_meaning: Sequence[UUID],
    by_words: Sequence[UUID],
    words_weight: float = WORDS_WEIGHT,
) -> list[UUID]:
    """Reciprocal Rank Fusion: складываем места, а не оценки разного масштаба."""
    scores: dict[UUID, float] = {}
    for ranking, weight in ((by_meaning, 1.0), (by_words, words_weight)):
        for place, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0) + weight / (RRF_K + place)
    return sorted(scores, key=lambda chunk_id: scores[chunk_id], reverse=True)
