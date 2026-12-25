from collections.abc import AsyncGenerator, Sequence

import anthropic
from anthropic.types.beta import (
    BetaMessageParam,
    BetaToolParam,
    BetaToolResultBlockParam,
    BetaUsage,
)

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
from ultima_harness.llm.catalog import AnthropicConfig
from ultima_harness.llm.errors import (
    LanguageModelError,
    ModelAccessError,
    ModelBillingError,
    ModelRateLimitError,
    ModelRequestError,
    ModelUnavailableError,
)

CHECK_TIMEOUT_SECONDS = 15
FALLBACKS_BETA = "server-side-fallback-2026-07-01"
STOP_REASONS = {
    "end_turn": StopReason.END_TURN,
    "stop_sequence": StopReason.END_TURN,
    "tool_use": StopReason.TOOL_USE,
    "max_tokens": StopReason.MAX_TOKENS,
    "refusal": StopReason.REFUSAL,
}


class AnthropicModel:
    """Claude через Messages API."""

    def __init__(
        self, client: anthropic.AsyncAnthropic, config: AnthropicConfig
    ) -> None:
        self._client = client
        self._config = config

    async def stream(
        self,
        *,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolDefinition],
    ) -> AsyncGenerator[StreamEvent]:
        config = self._config
        try:
            async with self._client.beta.messages.stream(
                model=config.model,
                max_tokens=config.max_tokens,
                system=system,
                messages=[_to_message(message) for message in messages],
                tools=[_to_tool(tool) for tool in tools],
                output_config=(
                    {"effort": config.effort} if config.effort else anthropic.omit
                ),
                # История растёт с каждым шагом: кеш не даёт платить за неё заново.
                cache_control={"type": "ephemeral"},
                # При отказе защитных фильтров ответит запасная модель.
                fallbacks="default" if config.fallbacks else anthropic.omit,
                betas=[FALLBACKS_BETA] if config.fallbacks else anthropic.omit,
            ) as stream:
                async for event in stream:
                    if event.type == "text":
                        yield TextChunk(event.text)
                response = await stream.get_final_message()
        except anthropic.AnthropicError as error:
            raise _translate_error(error) from error

        texts = [block.text for block in response.content if block.type == "text"]
        calls = [
            ToolCall(id=block.id, name=block.name, input=block.input)
            for block in response.content
            if block.type == "tool_use"
        ]
        yield TurnFinished(
            message=AssistantMessage(
                text="".join(texts), tool_calls=tuple(calls), raw=response.content
            ),
            stop_reason=STOP_REASONS.get(response.stop_reason or "", StopReason.OTHER),
            usage=_to_usage(response.usage),
        )


async def check_anthropic_key(client: anthropic.AsyncAnthropic) -> None:
    """Список моделей: самый лёгкий запрос с ключом, и он бесплатный."""
    try:
        await client.models.list(limit=1, timeout=CHECK_TIMEOUT_SECONDS)
    except anthropic.AnthropicError as error:
        raise _translate_error(error) from error


def _to_message(message: Message) -> BetaMessageParam:
    match message:
        case UserMessage(text=text):
            return {"role": "user", "content": text}
        case AssistantMessage(text=text, raw=raw):
            return {"role": "assistant", "content": text if raw is None else raw}
        case ToolResultsMessage(results=results):
            # Одним сообщением, иначе модель перестаёт вызывать их параллельно.
            return {"role": "user", "content": [_to_result(item) for item in results]}


def _to_result(result: ToolResult) -> BetaToolResultBlockParam:
    return {
        "type": "tool_result",
        "tool_use_id": result.tool_call_id,
        "content": result.output,
        "is_error": result.is_error,
    }


def _to_tool(tool: ToolDefinition) -> BetaToolParam:
    return {
        "name": tool.name,
        "description": tool.description,
        "input_schema": tool.input_schema,
    }


def _to_usage(usage: BetaUsage) -> Usage:
    return Usage(
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_read_tokens=usage.cache_read_input_tokens or 0,
        cache_write_tokens=usage.cache_creation_input_tokens or 0,
    )


def _translate_error(error: anthropic.AnthropicError) -> LanguageModelError:
    match error:
        # Раньше остальных: лимит расходов приходит с тем же 429, что и частые запросы.
        case (
            anthropic.APIStatusError(type="billing_error")
            | anthropic.APIStatusError(error_code="enforced_spend_limit_reached")
        ):
            return ModelBillingError()
        case anthropic.AuthenticationError() | anthropic.PermissionDeniedError():
            return ModelAccessError()
        case anthropic.RateLimitError():
            return ModelRateLimitError()
        case anthropic.BadRequestError() | anthropic.NotFoundError():
            return ModelRequestError()
        case anthropic.APIError():
            return ModelUnavailableError()
        case _:
            return ModelAccessError()
