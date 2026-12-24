import json
from collections.abc import AsyncGenerator, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

import openai
from openai.types import CompletionUsage
from openai.types.chat import (
    ChatCompletionAssistantMessageParam,
    ChatCompletionFunctionToolParam,
    ChatCompletionMessageParam,
)
from openai.types.chat.chat_completion_chunk import ChoiceDeltaToolCall

from ultima_harness.llm.base import (
    AssistantMessage,
    Message,
    StopReason,
    StreamEvent,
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
    ModelRateLimitError,
    ModelRequestError,
    ModelUnavailableError,
)

STOP_REASONS = {
    "stop": StopReason.END_TURN,
    "tool_calls": StopReason.TOOL_USE,
    "length": StopReason.MAX_TOKENS,
    "content_filter": StopReason.REFUSAL,
}


@dataclass(slots=True)
class _PartialCall:
    """Вызов инструмента, который приходит по частям."""

    id: str = ""
    name: str = ""
    arguments: str = ""

    def add(self, delta: ChoiceDeltaToolCall) -> None:
        self.id = self.id or delta.id or ""
        if delta.function:
            self.name = self.name or delta.function.name or ""
            self.arguments += delta.function.arguments or ""


class OpenAICompatibleModel:
    """Любой сервер с Chat Completions API: OpenAI, Ollama, LM Studio, vLLM и др."""

    def __init__(self, client: openai.AsyncOpenAI, model: str) -> None:
        self._client = client
        self._model = model

    async def stream(
        self,
        *,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolDefinition],
    ) -> AsyncGenerator[StreamEvent]:
        text = ""
        partial_calls: dict[int, _PartialCall] = {}
        finish_reason: str | None = None
        usage = Usage()
        try:
            stream = await self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system},
                    *(param for message in messages for param in _to_messages(message)),
                ],
                # Пустой список часть серверов отклоняет.
                tools=[_to_tool(tool) for tool in tools] or openai.omit,
                stream=True,
                stream_options={"include_usage": True},
            )
            async with stream:
                async for chunk in stream:
                    if chunk.usage:
                        usage = _to_usage(chunk.usage)
                    # Последний фрагмент содержит только расход токенов.
                    if not chunk.choices:
                        continue
                    choice = chunk.choices[0]
                    finish_reason = choice.finish_reason or finish_reason
                    if choice.delta.content:
                        text += choice.delta.content
                        yield TextChunk(choice.delta.content)
                    for delta in choice.delta.tool_calls or []:
                        partial_calls.setdefault(delta.index, _PartialCall()).add(delta)
        except openai.OpenAIError as error:
            raise _translate_error(error) from error

        if finish_reason is None:
            # Поток оборвался: ответ неполный, доверять ему нельзя.
            raise ModelUnavailableError
        calls = [partial_calls[index] for index in sorted(partial_calls)]
        yield TurnFinished(
            message=AssistantMessage(
                text=text,
                tool_calls=tuple(
                    ToolCall(
                        id=call.id,
                        name=call.name,
                        input=_parse_arguments(call.arguments),
                    )
                    for call in calls
                ),
                raw=_to_assistant_param(text, calls),
            ),
            stop_reason=_to_stop_reason(finish_reason, has_calls=bool(calls)),
            usage=usage,
        )


def _to_stop_reason(finish_reason: str, *, has_calls: bool) -> StopReason:
    # Некоторые серверы завершают вызов инструмента причиной "stop".
    if has_calls and finish_reason == "stop":
        return StopReason.TOOL_USE
    return STOP_REASONS.get(finish_reason, StopReason.OTHER)


def _parse_arguments(arguments: str) -> Any:
    """Разобрать JSON. Испорченный вернуть строкой: её отклонит проверка входа."""
    try:
        return json.loads(arguments or "{}")
    except json.JSONDecodeError:
        return arguments


def _to_assistant_param(
    text: str, calls: Sequence[_PartialCall]
) -> ChatCompletionAssistantMessageParam:
    param: ChatCompletionAssistantMessageParam = {"role": "assistant", "content": text}
    if calls:
        param["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.name, "arguments": call.arguments or "{}"},
            }
            for call in calls
        ]
    return param


def _to_messages(message: Message) -> Iterable[ChatCompletionMessageParam]:
    match message:
        case UserMessage(text=text):
            yield {"role": "user", "content": text}
        case AssistantMessage(text=text, raw=raw):
            yield _to_assistant_param(text, ()) if raw is None else raw
        case ToolResultsMessage(results=results):
            for result in results:
                yield {
                    "role": "tool",
                    "tool_call_id": result.tool_call_id,
                    "content": _to_output(result),
                }


def _to_output(result: ToolResult) -> str:
    # В этом API нет отдельного признака ошибки.
    return f"Error: {result.output}" if result.is_error else result.output


def _to_tool(tool: ToolDefinition) -> ChatCompletionFunctionToolParam:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.input_schema,
        },
    }


def _to_usage(usage: CompletionUsage) -> Usage:
    details = usage.prompt_tokens_details
    cached = (details.cached_tokens or 0) if details else 0
    return Usage(
        input_tokens=usage.prompt_tokens - cached,
        output_tokens=usage.completion_tokens,
        cache_read_tokens=cached,
    )


def _translate_error(error: openai.OpenAIError) -> LanguageModelError:
    match error:
        case openai.AuthenticationError() | openai.PermissionDeniedError():
            return ModelAccessError()
        case openai.RateLimitError():
            return ModelRateLimitError()
        case openai.BadRequestError() | openai.NotFoundError():
            return ModelRequestError()
        case _:
            return ModelUnavailableError()
