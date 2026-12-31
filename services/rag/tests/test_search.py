from collections.abc import Callable, Sequence
from datetime import timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from fake_atlassian import REDIRECT_URI, FakeAtlassian
from fake_embeddings import FakeEmbeddings
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Executable, delete, func, update

from ultima_rag.models import ConfluenceSpace
from ultima_rag.resources import Resources
from ultima_rag.services.search import merge_rankings

PATH = "/sources/confluence"
type Sync = Callable[[], bool]


@pytest.fixture
def connected(client: TestClient, atlassian: FakeAtlassian) -> TestClient:
    """Пользователь подключил Confluence и выбрал раздел 1."""
    atlassian.put_page("10", "Отпуска", "<p>Отпуск длится 28 дней.</p>")
    atlassian.put_page("11", "Дежурства", "<p>Ошибка PAY-4021: звонить дежурному.</p>")
    client.put(PATH, json={"code": "good-code", "redirect_uri": REDIRECT_URI})
    _select(client, "1")
    return client


def _select(client: TestClient, *ids: str) -> None:
    spaces = [{"site_id": "site-1", "id": id_} for id_ in ids]
    assert client.put(f"{PATH}/spaces", json={"spaces": spaces}).status_code == 204


def _search(client: TestClient, query: str, **options: Any) -> list[str]:
    response = client.post("/search", json={"query": query}, **options)
    assert response.status_code == 200
    return [chunk["title"] for chunk in response.json()["chunks"]]


def _state(client: TestClient) -> dict[str, Any]:
    (state,) = client.get(f"{PATH}/sync").json()
    return state


def _resources(client: TestClient) -> Resources:
    return cast("FastAPI", client.app).state.resources


def _page_reads(atlassian: FakeAtlassian) -> int:
    return sum("/v2/pages/" in request.url.path for request in atlassian.requests)


async def _run(resources: Resources, statement: Executable) -> None:
    async with resources.session_factory() as session:
        await session.execute(statement)
        await session.commit()


def _execute(client: TestClient, statement: Executable) -> None:
    assert client.portal is not None
    client.portal.call(_run, _resources(client), statement)


def _during_embedding(client: TestClient, statement: Executable) -> None:
    """Выполнить запрос, когда страница уже прочитана, но ещё не сохранена."""
    resources = _resources(client)
    embed = resources.embeddings.embed

    async def run_and_embed(texts: Sequence[str]) -> list[list[float]]:
        await _run(resources, statement)
        return await embed(texts)

    resources.embeddings.embed = run_and_embed


def test_selected_space_is_loaded_and_searched(
    connected: TestClient, sync: Sync
) -> None:
    assert _state(connected)["pending"] is True

    assert sync() is True
    assert sync() is False

    state = _state(connected)
    assert (state["pages"], state["pending"], state["error"]) == (2, False, None)
    assert state["synced_at"] is not None
    response = connected.post("/search", json={"query": "сколько дней отпуск"})
    assert response.json()["documents"] == 2
    assert response.json()["chunks"][0] == {
        "title": "Отпуска",
        "url": "https://site-1.atlassian.net/wiki/pages/10",
        "space": "RAG Test",
        "context": "Отпуска",
        "content": "Отпуск длится 28 дней.",
    }


def test_search_before_connecting_says_there_are_no_documents(
    client: TestClient, embeddings: FakeEmbeddings
) -> None:
    response = client.post("/search", json={"query": "отпуск"})

    assert response.json() == {"documents": 0, "chunks": []}


def test_words_are_found_without_the_embedding_model(
    connected: TestClient, sync: Sync, embeddings: FakeEmbeddings
) -> None:
    sync()
    embeddings.is_down = True

    # Другая форма слова и точный код.
    assert _search(connected, "отпусков") == ["Отпуска"]
    assert _search(connected, "что значит PAY-4021?") == ["Дежурства"]
    # Спецсимволы tsquery не ломают запрос.
    assert _search(connected, "!!! & | ( :* '") == []


def test_only_changed_pages_are_read_again(
    connected: TestClient, atlassian: FakeAtlassian, sync: Sync
) -> None:
    sync()
    assert _page_reads(atlassian) == 2
    atlassian.put_page("10", "Отпуска", "<p>Теперь 30 дней.</p>")
    connected.post(f"{PATH}/sync")

    sync()

    assert _page_reads(atlassian) == 3
    chunks = connected.post("/search", json={"query": "дней"}).json()["chunks"]
    assert "Теперь 30 дней." in [chunk["content"] for chunk in chunks]
    assert _state(connected)["pages"] == 2


def test_deleted_page_disappears(
    connected: TestClient, atlassian: FakeAtlassian, sync: Sync
) -> None:
    sync()
    del atlassian.pages["1"]["10"]
    connected.post(f"{PATH}/sync")

    sync()

    assert _search(connected, "отпуск") == ["Дежурства"]


def test_closed_space_disappears(
    connected: TestClient, atlassian: FakeAtlassian, sync: Sync
) -> None:
    sync()
    del atlassian.pages["1"]
    connected.post(f"{PATH}/sync")

    sync()

    state = _state(connected)
    assert (state["pages"], state["error"]) == (0, "space_unavailable")
    assert _search(connected, "отпуск") == []


def test_unselected_space_is_not_searched(connected: TestClient, sync: Sync) -> None:
    sync()

    _select(connected, "2")

    assert _search(connected, "отпуск") == []


def test_space_removed_during_sync_leaves_nothing(
    connected: TestClient, sync: Sync
) -> None:
    # Страница прочитана, а раздел в это время убрали из выбранных.
    _during_embedding(connected, delete(ConfluenceSpace))

    assert sync() is True

    assert connected.get(f"{PATH}/sync").json() == []


def test_other_users_pages_are_never_found(
    connected: TestClient, sync: Sync, authorize: Callable[[UUID], dict[str, str]]
) -> None:
    sync()

    stranger = authorize(uuid4())

    assert _search(connected, "отпуск", headers=stranger) == []
    assert connected.get(f"{PATH}/sync", headers=stranger).json() == []


def test_failure_keeps_loaded_pages_and_is_retried(
    connected: TestClient, embeddings: FakeEmbeddings, sync: Sync
) -> None:
    embeddings.is_down = True
    assert sync() is True
    assert _state(connected)["error"] == "embeddings_unavailable"

    embeddings.is_down = False
    connected.post(f"{PATH}/sync")
    sync()

    state = _state(connected)
    assert (state["pages"], state["error"]) == (2, None)


def test_revoked_access_is_shown(
    connected: TestClient, atlassian: FakeAtlassian, sync: Sync
) -> None:
    sync()
    atlassian.revoked = True
    connected.post(f"{PATH}/sync")

    sync()

    assert _state(connected)["error"] == "reconnect_required"


def test_vectors_of_wrong_size_are_not_saved(
    connected: TestClient, embeddings: FakeEmbeddings, sync: Sync
) -> None:
    embeddings.size = 8

    sync()

    assert _state(connected)["error"] == "embeddings_unavailable"


def test_another_embedding_model_reindexes_pages(
    connected: TestClient, embeddings: FakeEmbeddings, sync: Sync
) -> None:
    sync()
    _resources(connected).embeddings = embeddings.client(model="better")
    # Векторы старой модели с новыми не сравнивают.
    assert _search(connected, "отпуск") == []
    connected.post(f"{PATH}/sync")

    sync()

    assert _search(connected, "отпуск")[0] == "Отпуска"
    assert _state(connected)["pages"] == 2


def test_stopped_worker_returns_space_to_queue(
    connected: TestClient, atlassian: FakeAtlassian, sync: Sync
) -> None:
    service = _resources(connected).create_sync_service()
    assert connected.portal is not None

    # Останавливаемся после первой страницы.
    connected.portal.call(service.sync_next, lambda: _page_reads(atlassian) > 0)

    state = _state(connected)
    assert (state["pages"], state["pending"]) == (1, True)
    sync()
    assert _state(connected)["pages"] == 2
    # Уже загруженную страницу второй раз не читали.
    assert _page_reads(atlassian) == 2


def test_space_of_crashed_worker_is_taken_again(
    connected: TestClient, sync: Sync
) -> None:
    in_a_minute = func.now() + timedelta(minutes=1)
    _execute(connected, update(ConfluenceSpace).values(syncing_until=in_a_minute))
    # Раздел занят: второй воркер его не берёт.
    assert sync() is False

    minute_ago = func.now() - timedelta(minutes=1)
    _execute(connected, update(ConfluenceSpace).values(syncing_until=minute_ago))

    assert sync() is True
    assert _state(connected)["pages"] == 2


def test_refresh_requested_during_sync_is_not_lost(
    connected: TestClient, sync: Sync
) -> None:
    requested = update(ConfluenceSpace).values(next_sync_at=func.now())
    _during_embedding(connected, requested)

    sync()

    assert _state(connected)["pending"] is True


def test_rankings_are_merged_by_place() -> None:
    first, second, third = uuid4(), uuid4(), uuid4()

    merged = merge_rankings([first, second], [second, third])

    # second есть в обоих списках, а третий найден только по словам.
    assert merged == [second, first, third]
