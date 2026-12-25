from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx2
from anthropic import AsyncAnthropic, DefaultAsyncHttpxClient
from openai import AsyncOpenAI
from pydantic import SecretStr

from ultima_harness.config import OpenAISettings
from ultima_harness.exceptions import KeyRequiredError
from ultima_harness.llm.anthropic import AnthropicModel, check_anthropic_key
from ultima_harness.llm.base import LanguageModel
from ultima_harness.llm.catalog import (
    AnthropicConfig,
    ModelConfig,
    OpenAICompatibleConfig,
)
from ultima_harness.llm.openai_compatible import OpenAICompatibleModel
from ultima_harness.models import KeyProvider

ANTHROPIC_URL = "https://api.anthropic.com"


class LanguageModelFactory:
    """Создаёт модель под каждый запуск: ключ у каждого пользователя свой.

    Соединения при этом общие, поэтому сама модель ничего не держит
    и закрывать её не нужно.
    """

    def __init__(self, anthropic_http: httpx2.AsyncClient, openai: AsyncOpenAI) -> None:
        self._anthropic_http = anthropic_http
        self._openai = openai

    def create(self, config: ModelConfig, api_key: SecretStr | None) -> LanguageModel:
        match config:
            case AnthropicConfig():
                if api_key is None:
                    raise KeyRequiredError(KeyProvider.ANTHROPIC)
                return AnthropicModel(self._anthropic(api_key), config)
            case OpenAICompatibleConfig():
                return OpenAICompatibleModel(self._openai, config.model)

    async def check_key(self, provider: KeyProvider, api_key: SecretStr) -> None:
        """Бросает LanguageModelError, если провайдер не принял ключ."""
        match provider:
            case KeyProvider.ANTHROPIC:
                await check_anthropic_key(self._anthropic(api_key))

    def _anthropic(self, api_key: SecretStr) -> AsyncAnthropic:
        return AsyncAnthropic(
            api_key=api_key.get_secret_value(),
            # Явно: иначе SDK возьмёт адрес из ANTHROPIC_BASE_URL,
            # и ключ пользователя уйдёт туда.
            base_url=ANTHROPIC_URL,
            http_client=self._anthropic_http,
        )


@asynccontextmanager
async def open_model_factory(
    settings: OpenAISettings,
) -> AsyncGenerator[LanguageModelFactory]:
    async with (
        DefaultAsyncHttpxClient() as anthropic_http,
        AsyncOpenAI(
            api_key=settings.api_key.get_secret_value(), base_url=settings.base_url
        ) as openai,
    ):
        yield LanguageModelFactory(anthropic_http, openai)
