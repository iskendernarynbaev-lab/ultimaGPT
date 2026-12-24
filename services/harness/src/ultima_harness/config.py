from enum import StrEnum
from pathlib import Path
from typing import Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_CLAUDE_MODEL = "claude-opus-5-6"


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AUTH_", env_file=".env", extra="ignore"
    )

    jwt_public_key_file: Path = Path(".secrets/auth_jwt_public.pem")


class Provider(StrEnum):
    ANTHROPIC = "anthropic"
    OPENAI_COMPATIBLE = "openai_compatible"


class HarnessSettings(BaseSettings):
    """Для openai_compatible модель нужно указать явно: общего варианта нет."""

    model_config = SettingsConfigDict(
        env_prefix="HARNESS_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    provider: Provider = Provider.ANTHROPIC
    model: str = DEFAULT_CLAUDE_MODEL
    # Предохранитель от бесконечного цикла и неожиданных расходов.
    max_turns: int = Field(default=20, ge=1)

    @model_validator(mode="after")
    def check_model_is_chosen(self) -> Self:
        if self.provider is not Provider.ANTHROPIC and "model" not in (
            self.model_fields_set
        ):
            raise ValueError(f"HARNESS_MODEL is required for {self.provider}")
        return self


class AnthropicSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ANTHROPIC_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    # Если не задан, SDK сам ищет доступ: окружение или вход через `ant auth login`.
    api_key: SecretStr | None = None


class OpenAISettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OPENAI_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    base_url: str = "https://api.openai.com/v1"
    # Локальным серверам ключ не нужен, но SDK требует непустое значение.
    api_key: SecretStr = SecretStr("not-set")
