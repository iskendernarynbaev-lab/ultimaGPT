from collections.abc import Sequence
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from ultima_api.dependencies import ConversationServiceDep, CurrentUserIdDep
from ultima_api.models import Conversation
from ultima_api.schemas.conversation import ConversationCreate, ConversationResponse
from ultima_api.schemas.error import ErrorResponse

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post(
    "", status_code=status.HTTP_201_CREATED, response_model=ConversationResponse
)
async def create_conversation(
    payload: ConversationCreate,
    user_id: CurrentUserIdDep,
    service: ConversationServiceDep,
) -> Conversation:
    return await service.create(user_id, payload.title)


@router.get("", response_model=list[ConversationResponse])
async def list_conversations(
    user_id: CurrentUserIdDep,
    service: ConversationServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> Sequence[Conversation]:
    return await service.list_recent(user_id, limit=limit, offset=offset)


@router.get(
    "/{conversation_id}",
    response_model=ConversationResponse,
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
)
async def get_conversation(
    conversation_id: UUID, user_id: CurrentUserIdDep, service: ConversationServiceDep
) -> Conversation:
    return await service.get(user_id, conversation_id)


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
)
async def delete_conversation(
    conversation_id: UUID, user_id: CurrentUserIdDep, service: ConversationServiceDep
) -> None:
    await service.delete(user_id, conversation_id)
