"""Оба провайдера за настоящей фабрикой: видно, с каким ключом к ним пришли."""

import json
from typing import Any

import httpx2
from anthropic import DefaultAsyncHttpxClient
from openai import AsyncOpenAI
from openai import DefaultAsyncHttpxClient as OpenAIHttpClient
from provider_fakes import AnthropicFake, ErrorReply, Reply, openai_stream

from ultima_harness.llm.factory import LanguageModelFactory


class FakeProviders:
    def __init__(self) -> None:
        self.valid_keys: set[str] = set()
        self.is_down = False
        # (ключ, путь) каждого запроса к Anthropic.
        self.anthropic_requests: list[tuple[str, str]] = []
        self.local_requests = 0
        self.last_local_request: dict[str, Any] = {}

    def factory(self) -> LanguageModelFactory:
        return LanguageModelFactory(
            anthropic_http=DefaultAsyncHttpxClient(
                transport=httpx2.MockTransport(self._anthropic)
            ),
            openai=AsyncOpenAI(
                api_key="not-set",
                base_url="http://local/v1",
                http_client=OpenAIHttpClient(
                    transport=httpx2.MockTransport(self._local)
                ),
            ),
        )

    def _anthropic(self, request: httpx2.Request) -> httpx2.Response:
        assert request.url.host == "api.anthropic.com"
        key = request.headers["Authorization"].removeprefix("Bearer ")
        self.anthropic_requests.append((key, request.url.path))
        fake = AnthropicFake()
        if self.is_down:
            # Без повторов SDK: они только замедлили бы тест.
            response = fake.respond(ErrorReply(500))
            response.headers["x-should-retry"] = "false"
            return response
        if key not in self.valid_keys:
            return fake.respond(ErrorReply(401, type="authentication_error"))
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json={"data": [], "has_more": False})
        return fake.respond(Reply(text="Я Claude"))

    def _local(self, request: httpx2.Request) -> httpx2.Response:
        self.local_requests += 1
        self.last_local_request = json.loads(request.content)
        return openai_stream({"content": "Здравствуй\nмир"}, finish_reason="stop")
