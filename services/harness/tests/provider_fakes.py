"""Подделки API провайдеров: настоящие SDK разбирают настоящий формат потока."""

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx2
from anthropic import AsyncAnthropic, DefaultAsyncHttpxClient
from openai import AsyncOpenAI
from openai import DefaultAsyncHttpxClient as OpenAIHttpClient

from ultima_harness.llm.anthropic import AnthropicModel
from ultima_harness.llm.base import LanguageModel, StopReason
from ultima_harness.llm.catalog import AnthropicConfig
from ultima_harness.llm.openai_compatible import OpenAICompatibleModel

type Json = dict[str, Any]

CLAUDE = AnthropicConfig(
    id="claude",
    name="Claude",
    provider="anthropic",
    model="test-model",
    context_window=1000,
    max_tokens=100,
    effort="low",
    fallbacks=True,
)


@dataclass
class Reply:
    text: str = ""
    # (id, имя инструмента, вход в виде JSON-текста)
    calls: Sequence[tuple[str, str, str]] = ()
    stop_reason: StopReason = StopReason.END_TURN


@dataclass
class ErrorReply:
    status_code: int
    # Только у Anthropic: тип и код ошибки.
    type: str = "api_error"
    error_code: str | None = None


@dataclass
class FakeTransport:
    responses: list[httpx2.Response]
    requests: list[Json] = field(default_factory=list[Json])

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        return self.responses.pop(0)

    def build(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handle)


class ProviderFake(Protocol):
    def connect(
        self, *replies: Reply | ErrorReply
    ) -> tuple[LanguageModel, list[Json]]: ...


class AnthropicFake:
    def connect(
        self, *replies: Reply | ErrorReply, config: AnthropicConfig = CLAUDE
    ) -> tuple[LanguageModel, list[Json]]:
        transport = FakeTransport([self.respond(reply) for reply in replies])
        client = AsyncAnthropic(
            api_key="test",
            max_retries=0,
            http_client=DefaultAsyncHttpxClient(transport=transport.build()),
        )
        return AnthropicModel(client, config), transport.requests

    def respond(self, reply: Reply | ErrorReply) -> httpx2.Response:
        if isinstance(reply, ErrorReply):
            error = {
                "type": reply.type,
                "message": "secret detail",
                "details": {"error_code": reply.error_code},
            }
            return httpx2.Response(
                reply.status_code, json={"type": "error", "error": error}
            )
        return _sse((event["type"], event) for event in self._events(reply))

    def _events(self, reply: Reply) -> Iterable[Json]:
        message: Json = {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "test-model",
            "content": [],
            "stop_reason": None,
            "stop_sequence": None,
            "usage": {
                "input_tokens": 10,
                "output_tokens": 0,
                "cache_read_input_tokens": 3,
            },
        }
        yield {"type": "message_start", "message": message}
        for index, (start, deltas) in enumerate(self._blocks(reply)):
            yield {
                "type": "content_block_start",
                "index": index,
                "content_block": start,
            }
            for delta in deltas:
                yield {"type": "content_block_delta", "index": index, "delta": delta}
            yield {"type": "content_block_stop", "index": index}
        yield {
            "type": "message_delta",
            "delta": {"stop_reason": reply.stop_reason.value, "stop_sequence": None},
            "usage": {"output_tokens": 5},
        }
        yield {"type": "message_stop"}

    def _blocks(self, reply: Reply) -> Iterable[tuple[Json, list[Json]]]:
        yield (
            {"type": "thinking", "thinking": "", "signature": ""},
            [{"type": "signature_delta", "signature": "signed"}],
        )
        if reply.text:
            yield (
                {"type": "text", "text": ""},
                [{"type": "text_delta", "text": part} for part in _halves(reply.text)],
            )
        for call_id, name, arguments in reply.calls:
            yield (
                {"type": "tool_use", "id": call_id, "name": name, "input": {}},
                [
                    {"type": "input_json_delta", "partial_json": part}
                    for part in _halves(arguments)
                ],
            )


class OpenAIFake:
    FINISH_REASONS = {  # noqa: RUF012 - неизменяемая таблица
        StopReason.END_TURN: "stop",
        StopReason.TOOL_USE: "tool_calls",
        StopReason.MAX_TOKENS: "length",
        StopReason.REFUSAL: "content_filter",
    }

    def connect(self, *replies: Reply | ErrorReply) -> tuple[LanguageModel, list[Json]]:
        return self.connect_raw(*(self._respond(reply) for reply in replies))

    def connect_raw(
        self, *responses: httpx2.Response
    ) -> tuple[LanguageModel, list[Json]]:
        transport = FakeTransport(list(responses))
        client = AsyncOpenAI(
            api_key="test",
            base_url="http://test/v1",
            max_retries=0,
            http_client=OpenAIHttpClient(transport=transport.build()),
        )
        return OpenAICompatibleModel(client, "test-model"), transport.requests

    def _respond(self, reply: Reply | ErrorReply) -> httpx2.Response:
        if isinstance(reply, ErrorReply):
            return httpx2.Response(
                reply.status_code, json={"error": {"message": "secret detail"}}
            )
        return openai_stream(
            *self._deltas(reply), finish_reason=self.FINISH_REASONS[reply.stop_reason]
        )

    def _deltas(self, reply: Reply) -> Iterable[Json]:
        for part in _halves(reply.text):
            yield {"content": part}
        for index, (call_id, name, arguments) in enumerate(reply.calls):
            first, second = _halves(arguments)
            function = {"name": name, "arguments": first}
            yield {
                "tool_calls": [{"index": index, "id": call_id, "function": function}]
            }
            yield {"tool_calls": [{"index": index, "function": {"arguments": second}}]}


def openai_stream(*deltas: Json, finish_reason: str | None) -> httpx2.Response:
    def chunk(choices: list[Json], usage: Json | None = None) -> Json:
        return {
            "id": "chunk",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": "test-model",
            "choices": choices,
            "usage": usage,
        }

    def choice(delta: Json, reason: str | None = None) -> Json:
        return {"index": 0, "delta": delta, "finish_reason": reason}

    chunks = [chunk([choice(delta)]) for delta in deltas]
    if finish_reason:
        chunks.append(chunk([choice({}, finish_reason)]))
        usage = {
            "prompt_tokens": 13,
            "completion_tokens": 5,
            "total_tokens": 18,
            "prompt_tokens_details": {"cached_tokens": 3},
        }
        chunks.append(chunk([], usage))
    return _sse((None, item) for item in chunks)


def _halves(value: str) -> tuple[str, str]:
    middle = len(value) // 2
    return value[:middle], value[middle:]


def _sse(events: Iterable[tuple[str | None, Json]]) -> httpx2.Response:
    body = "".join(
        (f"event: {name}\n" if name else "") + f"data: {json.dumps(data)}\n\n"
        for name, data in events
    )
    return httpx2.Response(
        200, headers={"content-type": "text/event-stream"}, text=body
    )
