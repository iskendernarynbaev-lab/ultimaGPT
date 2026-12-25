import tomllib
from pathlib import Path
from typing import Annotated, ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ultima_harness.exceptions import UnknownModelError
from ultima_harness.models import KeyProvider

CATALOG_FILE = Path(__file__).parents[1] / "models.toml"


class _BaseConfig(BaseModel):
    # extra="forbid": опечатка в параметре не должна молча его отключать.
    model_config = ConfigDict(frozen=True, extra="forbid")

    # Чей ключ нужен модели. None – работает без ключа пользователя.
    key_provider: ClassVar[KeyProvider | None] = None

    id: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,50}$")]
    name: str
    # Как модель называет сам провайдер.
    model: str
    context_window: Annotated[int, Field(gt=0)]


class AnthropicConfig(_BaseConfig):
    key_provider = KeyProvider.ANTHROPIC

    provider: Literal["anthropic"]
    max_tokens: Annotated[int, Field(gt=0)]
    # Следующие параметры поддерживают не все модели Claude.
    effort: Literal["low", "medium", "high", "xhigh", "max"] | None = None
    fallbacks: bool = False


class OpenAICompatibleConfig(_BaseConfig):
    provider: Literal["openai_compatible"]


type ModelConfig = AnthropicConfig | OpenAICompatibleConfig


class ModelCatalog(BaseModel):
    default: str
    models: list[Annotated[ModelConfig, Field(discriminator="provider")]]

    @model_validator(mode="after")
    def check_ids(self) -> Self:
        ids = [model.id for model in self.models]
        if len(ids) != len(set(ids)):
            raise ValueError(f"Expected unique model ids, got {ids}")
        if self.default not in ids:
            raise ValueError(f"Expected default from {ids}, got {self.default!r}")
        return self

    def get(self, model_id: str) -> ModelConfig:
        for model in self.models:
            if model.id == model_id:
                return model
        raise UnknownModelError(model_id)


def load_catalog(path: Path = CATALOG_FILE) -> ModelCatalog:
    return ModelCatalog.model_validate(tomllib.loads(path.read_text("utf-8")))
