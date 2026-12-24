from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient
from scripted_model import ScriptedModel, turn

from ultima_harness.agent.runner import AgentRunner
from ultima_harness.dependencies import get_agent_runner
from ultima_harness.main import create_app
from ultima_harness.tools.base import ToolRegistry

RUN = {"messages": [{"role": "user", "content": "Привет"}]}


@pytest.fixture
def signing_key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


@pytest.fixture
def model() -> ScriptedModel:
    return ScriptedModel(turn("Здравствуй\nмир"))


@pytest.fixture
def anonymous_client(
    model: ScriptedModel,
    signing_key: Ed25519PrivateKey,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    key_file = tmp_path / "public.pem"
    key_file.write_bytes(
        signing_key.public_key().public_bytes(
            Encoding.PEM, PublicFormat.SubjectPublicKeyInfo
        )
    )
    monkeypatch.setenv("AUTH_JWT_PUBLIC_KEY_FILE", str(key_file))
    app = create_app()
    runner = AgentRunner(model, ToolRegistry([]), max_turns=5)
    app.dependency_overrides[get_agent_runner] = lambda: runner
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client(anonymous_client: TestClient, signing_key: Ed25519PrivateKey) -> TestClient:
    claims = {
        "iss": "ultima-auth",
        "aud": "ultima",
        "sub": str(uuid4()),
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    token = jwt.encode(claims, signing_key, algorithm="EdDSA")
    anonymous_client.headers["Authorization"] = f"Bearer {token}"
    return anonymous_client


def test_health_returns_ok(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/health").json() == {"status": "ok"}


def test_every_endpoint_except_health_requires_token(
    anonymous_client: TestClient, model: ScriptedModel
) -> None:
    paths: dict[str, dict[str, Any]] = anonymous_client.get("/openapi.json").json()[
        "paths"
    ]
    open_endpoints = {
        path
        for path, methods in paths.items()
        for method in methods
        if anonymous_client.request(method.upper(), path, json=RUN).status_code != 401
    }

    assert "/runs" in paths
    assert open_endpoints == {"/health"}
    assert model.requests == []


def test_run_is_streamed_as_server_sent_events(client: TestClient) -> None:
    response = client.post("/runs", json=RUN)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    lines = response.text.splitlines()
    names = [line.removeprefix("event: ") for line in lines if line[:6] == "event:"]
    assert names == ["text_delta", "run_finished"]


@pytest.mark.parametrize(
    "messages",
    [
        [],
        [{"role": "user", "content": ""}],
        [{"role": "assistant", "content": "a"}],
        [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}],
        [{"role": "system", "content": "a"}, {"role": "user", "content": "b"}],
    ],
    ids=["empty", "blank", "assistant-first", "assistant-last", "system-role"],
)
def test_invalid_history_is_rejected(
    client: TestClient, model: ScriptedModel, messages: list[dict[str, str]]
) -> None:
    response = client.post("/runs", json={"messages": messages})

    assert response.status_code == 422
    assert model.requests == []
