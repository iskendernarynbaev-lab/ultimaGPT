from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field


class DeletionRequest(BaseModel):
    ids: Annotated[list[UUID], Field(min_length=1, max_length=1000)]


class DeletionResponse(BaseModel):
    # Меньше, чем просили, если что-то уже удалено или принадлежит не тебе.
    deleted: int
