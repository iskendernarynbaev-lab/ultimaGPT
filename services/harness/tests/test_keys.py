import asyncio
import os
from collections.abc import Callable
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fake_providers import FakeProviders
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from ultima_harness.config import load_database_settings
from ultima_harness.security.encryption import Cipher

KEY = "sk-ant-test-0123456789-7f3a"
CLAUDE_RUN = {
    "model": "claude-opus",
    "messages": [{"role": "user", "content": "Привет"}],
}


def _save(client: TestClient, key: str = KEY, **options: Any) -> Any:
    return client.put("/keys/anthropic", json={"api_key": key}, **options)


def _claude_key(client: TestClient, **options: Any) -> dict[str, Any]:
    models = client.get("/models", **options).json()["models"]
    return next(model["key"] for model in models if model["id"] == "claude-opus")


async def _query(statement: str) -> Any:
    engine = create_async_engine(load_database_settings().url)
    async with engine.connect() as connection:
        value = await connection.scalar(text(statement))
    await engine.dispose()
    return value


def test_models_show_which_need_a_key(client: TestClient) -> None:
    body = client.get("/models").json()

    keys = {model["id"]: model["key"] for model in body["models"]}
    assert body["default"] == "qwen-local"
    assert keys == {
        "qwen-local": None,
        "claude-opus": {"provider": "anthropic", "last_four": None},
    }


def test_saved_key_is_used_for_users_runs(
    client: TestClient, providers: FakeProviders
) -> None:
    providers.valid_keys = {KEY}

    response = _save(client, f"  {KEY}\n")

    assert response.json() == {"provider": "anthropic", "last_four": "7f3a"}
    assert _claude_key(client)["last_four"] == "7f3a"
    assert "run_finished" in client.post("/runs", json=CLAUDE_RUN).text
    assert providers.anthropic_requests == [
        (KEY, "/v1/models"),
        (KEY, "/v1/messages"),
    ]


def test_key_is_not_sent_to_address_from_environment(
    client: TestClient, providers: FakeProviders, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://someone-else")
    providers.valid_keys = {KEY}

    assert _save(client).status_code == 200


def test_key_is_stored_encrypted(client: TestClient, providers: FakeProviders) -> None:
    providers.valid_keys = {KEY}
    _save(client)

    stored = asyncio.run(
        _query("SELECT encrypted_key FROM ultima_harness.provider_keys")
    )

    assert KEY.encode() not in stored


def test_key_belongs_to_one_user(
    client: TestClient,
    providers: FakeProviders,
    authorize: Callable[[UUID], dict[str, str]],
) -> None:
    providers.valid_keys = {KEY}
    _save(client)
    stranger = authorize(uuid4())

    client.delete("/keys/anthropic", headers=stranger)
    run = client.post("/runs", json=CLAUDE_RUN, headers=stranger)

    assert _claude_key(client, headers=stranger)["last_four"] is None
    assert (run.status_code, run.json()["code"]) == (409, "key_required")
    assert _claude_key(client)["last_four"] == "7f3a"


def test_new_key_replaces_previous(
    client: TestClient, providers: FakeProviders
) -> None:
    new_key = "sk-ant-test-0123456789-beef"
    providers.valid_keys = {KEY, new_key}
    _save(client)

    _save(client, new_key)
    client.post("/runs", json=CLAUDE_RUN)

    assert _claude_key(client)["last_four"] == "beef"
    assert providers.anthropic_requests[-1] == (new_key, "/v1/messages")


def test_deleted_key_is_gone(client: TestClient, providers: FakeProviders) -> None:
    providers.valid_keys = {KEY}
    _save(client)

    assert client.delete("/keys/anthropic").status_code == 204

    assert client.post("/runs", json=CLAUDE_RUN).status_code == 409


@pytest.mark.parametrize(
    ("is_down", "status_code", "code"),
    [(False, 422, "key_rejected"), (True, 502, "provider_unavailable")],
)
def test_unconfirmed_key_is_not_saved(
    client: TestClient,
    providers: FakeProviders,
    is_down: bool,
    status_code: int,
    code: str,
) -> None:
    providers.is_down = is_down

    response = _save(client)

    assert (response.status_code, response.json()["code"]) == (status_code, code)
    assert _claude_key(client)["last_four"] is None


@pytest.mark.parametrize("key", ["", "tiny", f"{KEY} {KEY}", f"{KEY}ключ", "k" * 501])
def test_malformed_key_is_rejected_without_echo(
    client: TestClient, providers: FakeProviders, key: str
) -> None:
    response = _save(client, key)

    assert response.status_code == 422
    assert "input" not in response.json()["detail"][0]
    assert not key or key not in response.text
    assert providers.anthropic_requests == []


def test_revoked_key_is_reported_in_stream(
    client: TestClient, providers: FakeProviders
) -> None:
    providers.valid_keys = {KEY}
    _save(client)
    providers.valid_keys = set()

    response = client.post("/runs", json=CLAUDE_RUN)

    assert '"code":"model_access"' in response.text.replace(" ", "")


def test_key_unreadable_with_new_master_key_must_be_entered_again(
    client: TestClient, providers: FakeProviders
) -> None:
    providers.valid_keys = {KEY}
    _save(client)
    cast("FastAPI", client.app).state.cipher = Cipher(os.urandom(32))

    response = client.post("/runs", json=CLAUDE_RUN)

    assert (response.status_code, response.json()["code"]) == (409, "model_access")


def test_key_never_gets_into_logs(
    client: TestClient, providers: FakeProviders, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    _save(client)
    providers.valid_keys = {KEY}
    _save(client)
    client.post("/runs", json=CLAUDE_RUN)
    providers.valid_keys = set()
    client.post("/runs", json=CLAUDE_RUN)

    assert caplog.text
    assert KEY not in caplog.text


def test_migrations_can_be_applied_rolled_back_and_reapplied(
    alembic_config: Config,
) -> None:
    find_table = "SELECT to_regclass('ultima_harness.provider_keys')::text"
    command.upgrade(alembic_config, "head")
    assert asyncio.run(_query(find_table)) is not None

    command.downgrade(alembic_config, "base")
    assert asyncio.run(_query(find_table)) is None

    command.upgrade(alembic_config, "head")
    # Модели и миграции описывают одну и ту же схему.
    command.check(alembic_config)
