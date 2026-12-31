from collections.abc import AsyncGenerator, Sequence
from typing import Any

from ultima_harness.llm.base import (
    AssistantMessage,
    Message,
    StopReason,
    StreamEvent,
    TextChunk,
    ToolCall,
    ToolDefinition,
    TurnFinished,
    Usage,
)


def turn(
    text: str = "",
    *calls: ToolCall,
    stop_reason: StopReason = StopReason.END_TURN,
) -> TurnFinished:
    return TurnFinished(
        message=AssistantMessage(text=text, tool_calls=calls),
        stop_reason=stop_reason,
        usage=Usage(input_tokens=10, output_tokens=5),
    )


def tool_turn(*calls: ToolCall) -> TurnFinished:
    return turn("", *calls, stop_reason=StopReason.TOOL_USE)


class ScriptedModel:
    """Модель-заглушка: отвечает по сценарию и запоминает полученные сообщения."""

    def __init__(self, *script: TurnFinished | Exception) -> None:
        self._script = list(script)
        self.requests: list[list[Message]] = []
        self.systems: list[str] = []

    async def stream(
        self,
        *,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolDefinition],
    ) -> AsyncGenerator[StreamEvent]:
        self.requests.append([*messages])
        self.systems.append(system)
        step = self._script.pop(0)
        if isinstance(step, Exception):
            raise step
        if step.message.text:
            yield TextChunk(step.message.text)
        yield step


def call(call_id: str, name: str, **tool_input: Any) -> ToolCall:
    return ToolCall(id=call_id, name=name, input=tool_input)
