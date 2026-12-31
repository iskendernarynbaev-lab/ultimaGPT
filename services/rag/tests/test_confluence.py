import asyncio
import os
from collections.abc import Callable
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fake_atlassian import CLIENT_SECRET, REDIRECT_URI, FakeAtlassian, space
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ultima_rag.config import AtlassianSettings, load_database_settings
from ultima_rag.security.encryption import Cipher

PATH = "/sources/confluence"
SITE = {
    "id": "site-1",
    "name": "Команда",
    "url": "https://site-1.atlassian.net",
}


def _connect(client: TestClient, code: str = "good-code", **options: Any) -> Any:
    payload = {"code": code, "redirect_uri": REDIRECT_URI}
    return client.put(PATH, json=payload, **options)


def _select(client: TestClient, *ids: str, site: str = "site-1") -> int:
    spaces = [{"site_id": site, "id": id_} for id_ in ids]
    return client.put(f"{PATH}/spaces", json={"spaces": spaces}).status_code


def _selected(client: TestClient) -> list[str]:
    spaces = client.get(f"{PATH}/spaces").json()
    return [item["name"] for item in spaces if item["selected"]]


async def _query(statement: str) -> Any:
    engine = create_async_engine(load_database_settings().url)
    async with engine.connect() as connection:
        value = await connection.scalar(text(statement))
    await engine.dispose()
    return value


def test_health_is_public_and_sources_are_not(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/health").json() == {"status": "ok"}
    paths = anonymous_client.get("/openapi.json").json()["paths"]
    statuses = {
        (path, method): anonymous_client.request(method.upper(), path).status_code
        for path, methods in paths.items()
        for method in methods
        if path != "/health"
    }
    assert statuses
    assert set(statuses.values()) == {401}


def test_server_without_atlassian_app_says_so(client: TestClient) -> None:
    assert client.get(PATH).json() == {"client_id": None, "sites": None}
    response = _connect(client)
    assert (response.status_code, response.json()["code"]) == (
        404,
        "confluence_disabled",
    )


def test_half_of_atlassian_settings_is_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ATLASSIAN_CLIENT_ID", "my-app")
    monkeypatch.setenv("ATLASSIAN_CLIENT_SECRET", "")

    with pytest.raises(ValueError, match="Expected both"):
        AtlassianSettings()


def test_connected_site_is_shown(client: TestClient, atlassian: FakeAtlassian) -> None:
    assert client.get(PATH).json() == {"client_id": "my-app", "sites": None}

    response = _connect(client)

    assert response.json() == {"client_id": "my-app", "sites": [SITE]}
    assert client.get(PATH).json() == response.json()


def test_code_can_not_be_used_twice(
    client: TestClient, atlassian: FakeAtlassian
) -> None:
    _connect(client)

    response = _connect(client)

    assert (response.status_code, response.json()["code"]) == (
        400,
        "confluence_rejected",
    )
    assert client.get(PATH).json()["sites"] == [SITE]


def test_account_without_confluence_is_not_connected(
    client: TestClient, atlassian: FakeAtlassian
) -> None:
    atlassian.sites = [FakeAtlassian.site("jira", "Jira", "read:jira-work")]

    response = _connect(client)

    assert (response.status_code, response.json()["code"]) == (
        422,
        "no_confluence_sites",
    )
    assert client.get(PATH).json()["sites"] is None


def test_all_visible_spaces_are_listed(
    client: TestClient, atlassian: FakeAtlassian
) -> None:
    atlassian.page_size = 2
    atlassian.spaces["site-1"].append(space("3", "Моё", "personal"))
    atlassian.sites.append(FakeAtlassian.site("site-2", "Архив"))
    atlassian.spaces["site-2"] = [space("1", "Старое")]
    _connect(client)

    spaces = client.get(f"{PATH}/spaces").json()

    assert [item["name"] for item in spaces] == ["RAG Test", "HR", "Моё", "Старое"]
    assert spaces[0] == {
        "site_id": "site-1",
        "id": "1",
        "key": "K1",
        "name": "RAG Test",
        "personal": False,
        "url": "https://site-1.atlassian.net/wiki/spaces/K1",
        "selected": False,
    }
    assert spaces[2]["personal"] is True


def test_selection_is_replaced(client: TestClient, atlassian: FakeAtlassian) -> None:
    _connect(client)

    assert _select(client, "1", "1") == 204
    assert _selected(client) == ["RAG Test"]
    assert _select(client, "1", "2") == 204
    assert _selected(client) == ["RAG Test", "HR"]
    assert _select(client) == 204
    assert _selected(client) == []


def test_space_unknown_to_confluence_is_rejected(
    client: TestClient, atlassian: FakeAtlassian
) -> None:
    _connect(client)
    _select(client, "1")

    assert _select(client, "2", "404") == 422
    assert _select(client, "1", site="site-2") == 422

    assert _selected(client) == ["RAG Test"]


def test_expired_token_is_refreshed_and_new_one_is_kept(
    client: TestClient, atlassian: FakeAtlassian
) -> None:
    atlassian.expires_in = 0
    _connect(client)

    # Refresh-токен одноразовый: второй запрос пройдёт, только если сохранён новый.
    assert client.get(f"{PATH}/spaces").status_code == 200
    atlassian.expires_in = 3600
    assert client.get(f"{PATH}/spaces").status_code == 200
    assert client.get(f"{PATH}/spaces").status_code == 200

    assert atlassian.refreshes == 2


@pytest.mark.parametrize("expires_in", [0, 3600])
def test_revoked_access_asks_to_reconnect(
    client: TestClient, atlassian: FakeAtlassian, expires_in: int
) -> None:
    atlassian.expires_in = expires_in
    _connect(client)
    atlassian.revoked = True

    response = client.get(f"{PATH}/spaces")

    assert (response.status_code, response.json()["code"]) == (
        409,
        "reconnect_required",
    )


def test_unavailable_atlassian_does_not_break_connection(
    client: TestClient, atlassian: FakeAtlassian
) -> None:
    atlassian.expires_in = 0
    _connect(client)
    atlassian.is_down = True

    response = client.get(f"{PATH}/spaces")

    assert (response.status_code, response.json()["code"]) == (
        502,
        "confluence_unavailable",
    )
    atlassian.is_down = False
    assert client.get(f"{PATH}/spaces").status_code == 200


def test_disconnecting_deletes_tokens_and_selection(
    client: TestClient, atlassian: FakeAtlassian
) -> None:
    _connect(client)
    _select(client, "1")

    assert client.delete(PATH).status_code == 204

    assert client.get(PATH).json()["sites"] is None
    assert client.get(f"{PATH}/spaces").status_code == 409
    tables = ("confluence_connections", "confluence_spaces")
    for table in tables:
        count = f"SELECT count(*) FROM ultima_rag.{table}"  # noqa: S608 - имя из списка выше
        assert asyncio.run(_query(count)) == 0


def test_reconnecting_keeps_only_spaces_of_available_sites(
    client: TestClient, atlassian: FakeAtlassian
) -> None:
    atlassian.sites.append(FakeAtlassian.site("site-2", "Архив"))
    atlassian.spaces["site-2"] = [space("9", "Старое")]
    _connect(client)
    _select(client, "9", site="site-2")
    atlassian.sites.pop(0)
    atlassian.codes = {"next"}
    _connect(client, "next")
    assert _selected(client) == ["Старое"]

    atlassian.sites = [FakeAtlassian.site("site-1", "Команда")]
    atlassian.codes = {"last"}
    _connect(client, "last")

    assert _selected(client) == []


def test_connection_belongs_to_one_user(
    client: TestClient,
    atlassian: FakeAtlassian,
    authorize: Callable[[UUID], dict[str, str]],
) -> None:
    _connect(client)
    stranger = authorize(uuid4())

    client.delete(PATH, headers=stranger)

    assert client.get(PATH, headers=stranger).json()["sites"] is None
    assert client.get(f"{PATH}/spaces", headers=stranger).status_code == 409
    assert client.get(PATH).json()["sites"] == [SITE]


def test_tokens_are_encrypted_and_not_logged(
    client: TestClient, atlassian: FakeAtlassian, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    atlassian.expires_in = 0
    _connect(client)
    client.get(f"{PATH}/spaces")
    _connect(client, "bad-code")

    for column, token in (("access", "access-2"), ("refresh", "refresh-2")):
        stored = asyncio.run(
            _query(
                f"SELECT encrypted_{column}_token FROM ultima_rag.confluence_connections"  # noqa: S608 - имя из списка выше
            )
        )
        assert token.encode() not in stored
        assert token not in caplog.text
    for secret in ("good-code", "bad-code", CLIENT_SECRET):
        assert secret not in caplog.text


def test_new_master_key_asks_to_reconnect(
    client: TestClient, atlassian: FakeAtlassian
) -> None:
    _connect(client)
    cast("FastAPI", client.app).state.resources.cipher = Cipher(os.urandom(32))

    assert client.get(f"{PATH}/spaces").json()["code"] == "reconnect_required"


def test_rejected_payload_is_not_echoed(client: TestClient) -> None:
    response = client.put(PATH, json={"code": "secret-code"})

    assert response.status_code == 422
    assert "secret-code" not in response.text


def test_migrations_can_be_applied_rolled_back_and_reapplied(
    alembic_config: Config,
) -> None:
    find_table = "SELECT to_regclass('ultima_rag.confluence_spaces')::text"
    command.upgrade(alembic_config, "head")
    assert asyncio.run(_query(find_table)) is not None

    command.downgrade(alembic_config, "base")
    assert asyncio.run(_query(find_table)) is None

    command.upgrade(alembic_config, "head")
    # Модели и миграции описывают одну и ту же схему.
    command.check(alembic_config)
