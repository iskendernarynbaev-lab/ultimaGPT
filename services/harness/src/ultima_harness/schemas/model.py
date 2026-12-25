from pydantic import BaseModel

from ultima_harness.schemas.key import KeyResponse


class ModelResponse(BaseModel):
    id: str
    name: str
    context_window: int
    # null: модель работает без ключа. last_four = null: ключ ещё не подключён.
    key: KeyResponse | None


class ModelsResponse(BaseModel):
    default: str
    models: list[ModelResponse]
