import json
from collections.abc import Callable
from typing import Any
from urllib.parse import quote
from uuid import UUID, uuid4

import pytest
from fake_harness import FakeHarness, finished, text
from fake_storage import FakeStorage
from fastapi.testclient import TestClient

MEBIBYTE = 1024 * 1024
FILE = {"name": "заметки.md", "content": "# План\n\tпункт\n"}


@pytest.fixture
def path(client: TestClient, harness: FakeHarness) -> str:
    conversation = client.post("/conversations", json={"title": "Тест"}).json()
    return f"/conversations/{conversation['id']}/messages"


def _ask(client: TestClient, path: str, *files: dict[str, str]) -> int:
    question = {"content": "Что внутри?", "model": "qwen", "attachments": files}
    return client.post(path, json=question).status_code


def _sent_messages(harness: FakeHarness) -> list[dict[str, Any]]:
    return json.loads(harness.requests[-1].content)["messages"]


def test_attached_files_reach_the_agent_unchanged(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    second = {"name": "b.txt", "content": "два"}
    harness.will_stream(text("План"), finished())

    assert _ask(client, path, FILE, second) == 200

    assert _sent_messages(harness) == [
        {"role": "user", "content": "Что внутри?", "attachments": [FILE, second]}
    ]


def test_agent_still_sees_files_of_earlier_questions(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    harness.will_stream(text("План"), finished())
    harness.will_stream(text("Да"), finished())

    _ask(client, path, FILE)
    _ask(client, path)

    first, _, last = _sent_messages(harness)
    assert first["attachments"] == [FILE]
    assert last["attachments"] == []


def test_message_list_describes_files_without_their_content(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    harness.will_stream(text("План"), finished())
    _ask(client, path, FILE)

    question, answer = client.get(path).json()

    [attachment] = question["attachments"]
    assert attachment.keys() == {"id", "name", "size", "deleted"}
    assert attachment["name"] == FILE["name"]
    assert attachment["size"] == len(FILE["content"].encode())
    assert answer["attachments"] == []


def test_files_of_exactly_one_mebibyte_are_accepted(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    harness.will_stream(text("Да"), finished())

    half = "я" * (MEBIBYTE // 4)
    files = [{"name": name, "content": half} for name in ("a", "b")]

    assert _ask(client, path, *files) == 200


@pytest.mark.parametrize(
    "files",
    [
        # Размер считается в байтах: одна буква кириллицы занимает два.
        [
            {"name": "a", "content": "я" * (MEBIBYTE // 2)},
            {"name": "b", "content": "b"},
        ],
        [{"name": "a", "content": "a"}] * 11,
        [{"name": "a", "content": "a\0b"}],
        [{"name": "a", "content": " \n"}],
        [{"name": "", "content": "a"}],
        [{"name": "a\nb", "content": "a"}],
        [{"name": "a" * 256, "content": "a"}],
    ],
    ids=["size", "count", "binary", "blank", "no-name", "name-lines", "long-name"],
)
def test_invalid_files_are_rejected(
    client: TestClient, harness: FakeHarness, path: str, files: list[dict[str, str]]
) -> None:
    assert _ask(client, path, *files) == 422
    assert harness.requests == []
    assert client.get(path).json() == []


def test_deleting_conversation_deletes_its_files(
    client: TestClient, harness: FakeHarness, storage: FakeStorage, path: str
) -> None:
    harness.will_stream(text("Да"), finished())
    _ask(client, path, FILE)
    assert len(storage.names()) == 1

    assert client.delete(path.removesuffix("/messages")).status_code == 204

    assert storage.names() == []


def test_reply_starts_with_ids_of_saved_files(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    harness.will_stream(text("Да"), finished())
    question = {"content": "?", "model": "qwen", "attachments": [FILE]}

    response = client.post(path, json=question)

    first = next(line for line in response.text.split("\n") if line[:5] == "data:")
    started = json.loads(first.removeprefix("data: "))
    assert started["attachments"] == client.get(path).json()[0]["attachments"]


def test_file_can_be_downloaded_unchanged(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    harness.will_stream(text("Да"), finished())
    _ask(client, path, FILE)
    [attachment] = client.get(path).json()[0]["attachments"]

    response = client.get(f"/attachments/{attachment['id']}")

    assert response.status_code == 200
    assert response.content == FILE["content"].encode()
    # Скачать, а не открыть: файл мог бы оказаться страницей со скриптом.
    assert response.headers["content-disposition"] == (
        f"attachment; filename*=UTF-8''{quote(FILE['name'])}"
    )
    assert response.headers["x-content-type-options"] == "nosniff"


def test_foreign_file_looks_missing(
    client: TestClient,
    harness: FakeHarness,
    path: str,
    authorize: Callable[[UUID], dict[str, str]],
) -> None:
    harness.will_stream(text("Да"), finished())
    _ask(client, path, FILE)
    [attachment] = client.get(path).json()[0]["attachments"]

    foreign = client.get(f"/attachments/{attachment['id']}", headers=authorize(uuid4()))

    assert foreign.status_code == 404
    assert client.get(f"/attachments/{uuid4()}").status_code == 404


def test_question_is_not_saved_when_storage_is_down(
    client: TestClient, harness: FakeHarness, storage: FakeStorage, path: str
) -> None:
    storage.broken = True

    assert _ask(client, path, FILE) == 503

    assert client.get(path).json() == []
    assert harness.requests == []


def test_files_of_rejected_question_are_removed(
    client: TestClient, harness: FakeHarness, storage: FakeStorage, path: str
) -> None:
    assert _ask(client, f"/conversations/{uuid4()}/messages", FILE) == 404

    assert storage.names() == []


def test_reply_fails_when_earlier_files_can_not_be_read(
    client: TestClient, harness: FakeHarness, storage: FakeStorage, path: str
) -> None:
    harness.will_stream(text("Да"), finished())
    _ask(client, path, FILE)
    storage.broken = True

    _ask(client, path)

    # Без файла модель ответила бы уверенно, но неверно.
    assert len(harness.requests) == 1
    assert client.get(path).json()[-1]["status"] == "failed"


def test_agent_is_told_about_lost_file(
    client: TestClient, harness: FakeHarness, storage: FakeStorage, path: str
) -> None:
    harness.will_stream(text("Да"), finished())
    harness.will_stream(text("Да"), finished())
    _ask(client, path, FILE)
    [attachment] = client.get(path).json()[0]["attachments"]
    storage.lose_everything()

    assert _ask(client, path) == 200

    [file] = _sent_messages(harness)[0]["attachments"]
    assert file["name"] == FILE["name"]
    assert "no longer available" in file["content"]
    assert client.get(f"/attachments/{attachment['id']}").status_code == 404


def test_conversation_is_deleted_even_when_storage_is_down(
    client: TestClient, harness: FakeHarness, storage: FakeStorage, path: str
) -> None:
    harness.will_stream(text("Да"), finished())
    _ask(client, path, FILE)
    storage.broken = True

    assert client.delete(path.removesuffix("/messages")).status_code == 204
    assert client.get(path).status_code == 404
