"""Интерфейс языковой модели. Цикл агента знает только его, а не провайдеров.

Чтобы подключить нового провайдера, нужно написать класс с методом stream
и добавить его в llm/factory.py.
"""

from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol


class StopReason(StrEnum):
    END_TURN = "end_turn"
    TOOL_USE = "tool_use"
    MAX_TOKENS = "max_tokens"
    REFUSAL = "refusal"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class Usage:
    """Расход токенов. input_tokens не включает прочитанное из кеша."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
            cache_write_tokens=self.cache_write_tokens + other.cache_write_tokens,
        )


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ToolCall:
    """Просьба модели вызвать инструмент. input не проверен и может быть любым."""

    id: str
    name: str
    input: Any


@dataclass(frozen=True, slots=True)
class ToolResult:
    tool_call_id: str
    output: str
    is_error: bool = False


@dataclass(frozen=True, slots=True)
class UserMessage:
    text: str


@dataclass(frozen=True, slots=True)
class AssistantMessage:
    text: str
    tool_calls: tuple[ToolCall, ...] = ()
    # Ответ в формате провайдера. Адаптер возвращает его модели без изменений:
    # в нём бывает то, чего нет в общих полях, например блоки рассуждений.
    raw: Any = None


@dataclass(frozen=True, slots=True)
class ToolResultsMessage:
    results: tuple[ToolResult, ...]


type Message = UserMessage | AssistantMessage | ToolResultsMessage


@dataclass(frozen=True, slots=True)
class TextChunk:
    text: str


@dataclass(frozen=True, slots=True)
class TurnFinished:
    message: AssistantMessage
    stop_reason: StopReason
    usage: Usage


type StreamEvent = TextChunk | TurnFinished


class LanguageModel(Protocol):
    def stream(
        self,
        *,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolDefinition],
    ) -> AsyncGenerator[StreamEvent]:
        """Получить один ответ модели.

        Сначала идут TextChunk, последним всегда TurnFinished. Ошибки провайдера
        адаптер переводит в LanguageModelError.
        """
        ...
