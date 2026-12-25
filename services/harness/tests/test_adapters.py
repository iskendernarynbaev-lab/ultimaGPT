"""Одни и те же сценарии для всех провайдеров: адаптеры должны вести себя одинаково."""

import asyncio
import json
from collections.abc import Sequence
from typing import Any

import pytest
from provider_fakes import (
    CLAUDE,
    AnthropicFake,
    ErrorReply,
    OpenAIFake,
    ProviderFake,
    Reply,
    openai_stream,
)

from ultima_harness.llm.base import (
    LanguageModel,
    Message,
    StopReason,
    TextChunk,
    ToolCall,
    ToolDefinition,
    ToolResult,
    ToolResultsMessage,
    TurnFinished,
    Usage,
    UserMessage,
)
from ultima_harness.llm.errors import (
    LanguageModelError,
    ModelAccessError,
    ModelBillingError,
    ModelRateLimitError,
    ModelRequestError,
    ModelUnavailableError,
)

HELLO = UserMessage("Привет")
TOOL = ToolDefinition("echo", "Echo", {"type": "object", "properties": {}})
TWO_CALLS = Reply(
    text="Сейчас",
    calls=[("call_1", "echo", '{"value": "a"}'), ("call_2", "echo", '{"value": "b"}')],
    stop_reason=StopReason.TOOL_USE,
)

every_provider = pytest.mark.parametrize(
    "provider", [AnthropicFake(), OpenAIFake()], ids=["anthropic", "openai"]
)


def _ask(
    model: LanguageModel, messages: Sequence[Message] = (HELLO,)
) -> tuple[list[str], TurnFinished]:
    async def collect() -> tuple[list[str], TurnFinished]:
        chunks: list[str] = []
        async for event in model.stream(
            system="Be brief", messages=messages, tools=[TOOL]
        ):
            if isinstance(event, TextChunk):
                chunks.append(event.text)
            else:
                return chunks, event
        raise AssertionError("Expected TurnFinished")

    return asyncio.run(collect())


@every_provider
def test_text_arrives_in_chunks(provider: ProviderFake) -> None:
    model, _ = provider.connect(Reply(text="Здравствуй"))

    chunks, finished = _ask(model)

    assert len(chunks) == 2
    assert "".join(chunks) == finished.message.text == "Здравствуй"
    assert finished.stop_reason is StopReason.END_TURN


@every_provider
def test_usage_separates_cached_tokens(provider: ProviderFake) -> None:
    model, _ = provider.connect(Reply(text="Здравствуй"))

    _, finished = _ask(model)

    assert finished.usage == Usage(
        input_tokens=10, output_tokens=5, cache_read_tokens=3
    )


@every_provider
def test_parallel_tool_calls_are_assembled(provider: ProviderFake) -> None:
    model, _ = provider.connect(TWO_CALLS)

    _, finished = _ask(model)

    assert finished.stop_reason is StopReason.TOOL_USE
    assert finished.message.tool_calls == (
        ToolCall("call_1", "echo", {"value": "a"}),
        ToolCall("call_2", "echo", {"value": "b"}),
    )


@every_provider
def test_request_contains_system_prompt_and_tools(provider: ProviderFake) -> None:
    model, requests = provider.connect(Reply(text="ok"))

    _ask(model)

    body = json.dumps(requests[0])
    assert requests[0]["model"] == "test-model"
    assert "Be brief" in body
    assert "echo" in json.dumps(requests[0]["tools"])


@every_provider
@pytest.mark.parametrize("reason", [StopReason.MAX_TOKENS, StopReason.REFUSAL])
def test_interrupted_answer_keeps_its_reason(
    provider: ProviderFake, reason: StopReason
) -> None:
    model, _ = provider.connect(Reply(text="Нача", stop_reason=reason))

    assert _ask(model)[1].stop_reason is reason


@every_provider
@pytest.mark.parametrize(
    ("status_code", "expected"),
    [
        (401, ModelAccessError),
        (403, ModelAccessError),
        (400, ModelRequestError),
        (404, ModelRequestError),
        (429, ModelRateLimitError),
        (500, ModelUnavailableError),
    ],
)
def test_provider_errors_are_translated(
    provider: ProviderFake, status_code: int, expected: type[LanguageModelError]
) -> None:
    model, _ = provider.connect(ErrorReply(status_code))

    with pytest.raises(expected) as caught:
        _ask(model)

    assert "secret detail" not in str(caught.value)


def _continue_after_tools(provider: ProviderFake) -> list[dict[str, Any]]:
    model, requests = provider.connect(TWO_CALLS, Reply(text="Готово"))
    _, first = _ask(model)
    results = ToolResultsMessage(
        (ToolResult("call_1", "a"), ToolResult("call_2", "no file", is_error=True))
    )
    _ask(model, [HELLO, first.message, results])
    return requests[1]["messages"]


def test_anthropic_gets_its_blocks_back_with_reasoning() -> None:
    _, assistant, results = _continue_after_tools(AnthropicFake())

    blocks: list[dict[str, Any]] = assistant["content"]
    assert [block["type"] for block in blocks] == [
        "thinking",
        "text",
        "tool_use",
        "tool_use",
    ]
    assert blocks[0]["signature"] == "signed"
    assert results == {
        "role": "user",
        "content": [
            {
                "type": "tool_result",
                "tool_use_id": "call_1",
                "content": "a",
                "is_error": False,
            },
            {
                "type": "tool_result",
                "tool_use_id": "call_2",
                "content": "no file",
                "is_error": True,
            },
        ],
    }


def test_openai_gets_separate_tool_messages() -> None:
    _, _, assistant, *results = _continue_after_tools(OpenAIFake())

    assert "call_2" in json.dumps(assistant["tool_calls"])
    assert results == [
        {"role": "tool", "tool_call_id": "call_1", "content": "a"},
        {"role": "tool", "tool_call_id": "call_2", "content": "Error: no file"},
    ]


def test_openai_tool_call_finished_with_stop_is_still_a_tool_call() -> None:
    function = {"name": "echo", "arguments": ""}
    delta = {"tool_calls": [{"index": 0, "id": "call_1", "function": function}]}
    model, _ = OpenAIFake().connect_raw(openai_stream(delta, finish_reason="stop"))

    _, finished = _ask(model)

    assert finished.stop_reason is StopReason.TOOL_USE
    assert finished.message.tool_calls == (ToolCall("call_1", "echo", {}),)


def test_openai_broken_arguments_are_passed_as_text() -> None:
    reply = Reply(
        calls=[("call_1", "echo", '{"value": ')], stop_reason=StopReason.TOOL_USE
    )
    model, _ = OpenAIFake().connect(reply)

    assert _ask(model)[1].message.tool_calls[0].input == '{"value": '


def test_openai_stream_cut_off_midway_is_an_error() -> None:
    model, _ = OpenAIFake().connect_raw(
        openai_stream({"content": "Нача"}, finish_reason=None)
    )

    with pytest.raises(ModelUnavailableError):
        _ask(model)


@pytest.mark.parametrize(
    "reply",
    [
        ErrorReply(402, type="billing_error"),
        ErrorReply(
            429, type="rate_limit_error", error_code="enforced_spend_limit_reached"
        ),
    ],
    ids=["no-credits", "spend-limit"],
)
def test_anthropic_billing_problem_is_not_a_rate_limit(reply: ErrorReply) -> None:
    model, _ = AnthropicFake().connect(reply)

    with pytest.raises(ModelBillingError):
        _ask(model)


def test_anthropic_gets_parameters_of_chosen_model() -> None:
    model, requests = AnthropicFake().connect(Reply(text="ok"))

    _ask(model)

    assert requests[0]["max_tokens"] == 100
    assert requests[0]["output_config"] == {"effort": "low"}
    assert requests[0]["fallbacks"] == "default"


def test_anthropic_does_not_get_unsupported_parameters() -> None:
    config = CLAUDE.model_copy(update={"effort": None, "fallbacks": False})
    model, requests = AnthropicFake().connect(Reply(text="ok"), config=config)

    _ask(model)

    assert not {"output_config", "fallbacks"} & requests[0].keys()
