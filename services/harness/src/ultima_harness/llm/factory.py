from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from anthropic import AsyncAnthropic
from openai import AsyncOpenAI

from ultima_harness.config import (
    AnthropicSettings,
    HarnessSettings,
    OpenAISettings,
    Provider,
)
from ultima_harness.llm.anthropic import AnthropicModel
from ultima_harness.llm.base import LanguageModel
from ultima_harness.llm.openai_compatible import OpenAICompatibleModel


@asynccontextmanager
async def open_language_model(
    settings: HarnessSettings,
) -> AsyncGenerator[LanguageModel]:
    """Создать модель выбранного провайдера и закрыть её соединения при выходе."""
    match settings.provider:
        case Provider.ANTHROPIC:
            api_key = AnthropicSettings().api_key
            async with AsyncAnthropic(
                api_key=api_key.get_secret_value() if api_key else None
            ) as client:
                yield AnthropicModel(client, settings.model)
        case Provider.OPENAI_COMPATIBLE:
            openai_settings = OpenAISettings()
            async with AsyncOpenAI(
                api_key=openai_settings.api_key.get_secret_value(),
                base_url=openai_settings.base_url,
            ) as client:
                yield OpenAICompatibleModel(client, settings.model)
