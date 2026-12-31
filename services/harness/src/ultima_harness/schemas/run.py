from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from ultima_harness.agent.prompts import FileAccess


class ChatAttachment(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=255)]
    content: Annotated[str, Field(min_length=1, max_length=1024 * 1024)]


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    # С запасом: ответ агента складывается из нескольких шагов модели.
    content: Annotated[str, Field(min_length=1, max_length=1_000_000)]
    # Текстовые файлы, приложенные к вопросу.
    attachments: Annotated[list[ChatAttachment], Field(max_length=10)] = []


class RunAgent(BaseModel):
    """Настройки агента. Хранит их api, harness получает с каждым запуском."""

    name: Annotated[str, Field(min_length=1, max_length=40)]
    instructions: Annotated[str, Field(max_length=4000)] = ""
    search_documents: bool
    files: FileAccess = "none"


class RunRequest(BaseModel):
    """Вся история диалога: сервис её не хранит."""

    # id из каталога, а не название у провайдера.
    model: Annotated[str, Field(min_length=1, max_length=50)]
    messages: Annotated[list[ChatMessage], Field(min_length=1, max_length=200)]
    # Без агента отвечает обычный помощник со всеми инструментами.
    agent: RunAgent | None = None

    @model_validator(mode="after")
    def check_starts_and_ends_with_user(self) -> Self:
        if self.messages[0].role != "user" or self.messages[-1].role != "user":
            raise ValueError("first and last messages must have role 'user'")
        return self
