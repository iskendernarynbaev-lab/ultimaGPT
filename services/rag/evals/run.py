"""Качество поиска: попадает ли нужный кусок в результаты.

Настоящие модель эмбеддингов и Postgres (временный), страницы учебные.
Сравнивает способы поиска и размеры кусков.
"""

import asyncio
import logging
import sys
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from uuid import UUID, uuid4

import httpx
from sqlalchemy import func, make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.schema import CreateSchema
from sqlalchemy.sql import text
from testcontainers.community.postgres import PostgresContainer

from ultima_rag.config import EmbeddingSettings
from ultima_rag.db.base import DB_SCHEMA, Base
from ultima_rag.db.session import create_engine, create_session_factory
from ultima_rag.embeddings import EmbeddingClient
from ultima_rag.indexing.chunks import MAX_CHARS, PageChunk, split_page
from ultima_rag.models import Chunk, ConfluenceConnection, ConfluenceSpace, Document
from ultima_rag.repositories.search import SearchRepository
from ultima_rag.services.search import CANDIDATES, merge_rankings

ROOT = Path(__file__).parent
SIZES = (400, 800, MAX_CHARS)
# Столько кусков получает модель.
TOP = 6
# Вес поиска по словам, у поиска по смыслу всегда 1.
WEIGHTS = (0.1, 0.3, 0.5, 1.0)

logger = logging.getLogger("eval")


@dataclass(frozen=True, slots=True)
class Question:
    page: str
    query: str
    answer: str
    # Вопрос состоит из точного названия или кода.
    exact: bool = False


class _TitleReader(HTMLParser):
    title = ""

    def handle_data(self, data: str) -> None:
        if self.lasttag == "title" and not self.title:
            self.title = data.strip()


def read_pages() -> dict[str, tuple[str, str]]:
    """Страницы: имя файла → название и разметка."""
    pages: dict[str, tuple[str, str]] = {}
    for path in sorted((ROOT / "pages").glob("*.html")):
        head, body = path.read_text().split("</title>", 1)
        reader = _TitleReader()
        reader.feed(f"{head}</title>")
        pages[path.stem] = (reader.title, body)
    return pages


async def index(
    sessions: async_sessionmaker[AsyncSession],
    embeddings: EmbeddingClient,
    size: int,
) -> UUID:
    """Проиндексировать страницы для нового пользователя: размеры не смешиваются."""
    user_id = uuid4()
    chunks: list[tuple[str, str, int, PageChunk]] = [
        (name, title, position, chunk)
        for name, (title, storage) in read_pages().items()
        for position, chunk in enumerate(
            split_page(title, storage, max_chars=size, min_chars=size // 4)
        )
    ]
    vectors = await embeddings.embed([chunk.text for *_, chunk in chunks])
    async with sessions() as session:
        session.add(
            ConfluenceConnection(
                user_id=user_id,
                encrypted_access_token=b"",
                encrypted_refresh_token=b"",
                access_expires_at=func.now(),
                sites=[],
            )
        )
        await session.flush()
        session.add(
            ConfluenceSpace(
                user_id=user_id, site_id="s", space_id="1", key="E", name="Eval"
            )
        )
        await session.flush()
        documents = {
            name: Document(
                id=uuid4(),
                user_id=user_id,
                site_id="s",
                space_id="1",
                page_id=name,
                version=1,
                index_version="eval",
                title=title,
                url=name,
            )
            for name, title, *_ in chunks
        }
        session.add_all(documents.values())
        await session.flush()
        session.add_all(
            Chunk(
                document_id=documents[name].id,
                position=position,
                context=chunk.context,
                content=chunk.content,
                embedding=vector,
            )
            for (name, _, position, chunk), vector in zip(chunks, vectors, strict=True)
        )
        await session.commit()
    average = sum(len(chunk.content) for *_, chunk in chunks) // len(chunks)
    logger.info("\nchunk <= %s chars: %s chunks, avg %s", size, len(chunks), average)
    return user_id


async def evaluate(
    sessions: async_sessionmaker[AsyncSession],
    user_id: UUID,
    questions: Sequence[Question],
    vectors: Sequence[list[float]],
) -> None:
    places: dict[str, list[int | None]] = {}
    for question, vector in zip(questions, vectors, strict=True):
        async with sessions() as session:
            repository = SearchRepository(session, user_id, "eval")
            words = await repository.find_by_words(question.query, CANDIDATES)
            meaning = await repository.find_by_meaning(vector, CANDIDATES)
            found = await repository.get({*words, *meaning})
        rankings = {"words": words, "meaning": meaning}
        for weight in WEIGHTS:
            rankings[f"hybrid {weight}"] = merge_rankings(meaning, words, weight)
        for name, ranking in rankings.items():
            place = next(
                (
                    number
                    for number, chunk_id in enumerate(ranking, start=1)
                    if found[chunk_id].url == question.page
                    and question.answer in found[chunk_id].content
                ),
                None,
            )
            places.setdefault(name, []).append(place)
    for name, values in places.items():
        groups = (
            [p for p, q in zip(values, questions, strict=True) if q.exact is exact]
            for exact in (False, True)
        )
        logger.info("  %-10s %s", name, "  |  ".join(map(describe, groups)))


def describe(places: Sequence[int | None]) -> str:
    hits = [place for place in places if place is not None]
    first = sum(place == 1 for place in hits) / len(places)
    top = sum(place <= TOP for place in hits) / len(places)
    mrr = sum(1 / place for place in hits) / len(places)
    return f"first {first:4.0%}, top {TOP} {top:4.0%}, MRR {mrr:.2f}"


async def run() -> None:
    data = tomllib.loads((ROOT / "questions.toml").read_text())
    questions = [Question(**item) for item in data["questions"]]
    settings = EmbeddingSettings()
    with PostgresContainer("pgvector/pgvector:pg16", driver="asyncpg") as postgres:
        engine = create_engine(make_url(postgres.get_connection_url()))
        async with engine.begin() as connection:
            await connection.execute(CreateSchema(DB_SCHEMA))
            await connection.execute(text("CREATE EXTENSION vector"))
            await connection.run_sync(Base.metadata.create_all)
        sessions = create_session_factory(engine)
        async with httpx.AsyncClient(timeout=120, trust_env=False) as http:
            embeddings = EmbeddingClient(
                http, base_url=settings.base_url, model=settings.model
            )
            vectors = await embeddings.embed([item.query for item in questions])
            logger.info("%s questions, model %s", len(questions), settings.model)
            logger.info("ordinary questions  |  exact names and codes")
            for size in SIZES:
                user_id = await index(sessions, embeddings, size)
                await evaluate(sessions, user_id, questions, vectors)
        await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(message)s", stream=sys.stdout)
    logger.setLevel(logging.INFO)
    asyncio.run(run())
