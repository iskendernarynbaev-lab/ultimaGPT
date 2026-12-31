from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ultima_api.models.agent import AGENT_NAME_MAX_LENGTH
from ultima_api.schemas.message import MODEL_PATTERN

INSTRUCTIONS_MAX_LENGTH = 4000

type FileAccess = Literal["none", "read", "write"]


class AgentWrite(BaseModel):
    """Все настройки сразу: так же их показывает и отправляет форма."""

    # Без управляющих символов: имя попадает в одну строку промпта.
    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=AGENT_NAME_MAX_LENGTH,
            pattern=r"^[^\x00-\x1f\x7f]+$",
        ),
    ]
    color: Literal["violet", "sky", "mint", "amber", "rose"]
    # NUL не хранит Postgres.
    instructions: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            max_length=INSTRUCTIONS_MAX_LENGTH,
            pattern=r"^[^\x00]*$",
        ),
    ] = ""
    # id из каталога harness. Есть ли там такая модель, проверяет он сам.
    model: Annotated[str, Field(pattern=MODEL_PATTERN)]
    search_documents: bool
    files: FileAccess = "none"


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    color: str
    instructions: str
    model: str
    search_documents: bool
    files: str
    created_at: datetime
