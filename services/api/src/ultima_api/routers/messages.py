from collections.abc import AsyncIterator, Sequence
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.sse import EventSourceResponse, ServerSentEvent

from ultima_api.dependencies import AccessTokenDep, ChatServiceDep, CurrentUserIdDep
from ultima_api.models import Message
from ultima_api.schemas.error import ErrorResponse
from ultima_api.schemas.message import MessageCreate, MessageResponse
from ultima_api.services.chat import Question, ReplyEvent, TextFile

router = APIRouter(
    prefix="/conversations/{conversation_id}/messages",
    tags=["messages"],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
)


async def open_reply(
    conversation_id: UUID,
    payload: MessageCreate,
    user_id: CurrentUserIdDep,
    access_token: AccessTokenDep,
    service: ChatServiceDep,
) -> AsyncIterator[AsyncIterator[ReplyEvent]]:
    """Начать ответ до отправки заголовков, пока ещё можно вернуть 404 или 409.

    Завершение ответа тоже здесь: зависимость закрывается всегда, а генератор
    эндпоинта при отключении клиента FastAPI может бросить недочитанным.
    """
    question = Question(
        content=payload.content,
        model=payload.model,
        files=[TextFile(file.name, file.content) for file in payload.attachments],
    )
    async with service.reply(
        user_id, conversation_id, question, access_token=access_token
    ) as events:
        yield events


@router.post(
    "",
    response_class=EventSourceResponse,
    responses={status.HTTP_409_CONFLICT: {"model": ErrorResponse}},
)
async def send_message(
    events: Annotated[AsyncIterator[ReplyEvent], Depends(open_reply)],
) -> AsyncIterator[ServerSentEvent]:
    """Отправить сообщение и получать события ответа по мере появления (SSE)."""
    async for event in events:
        yield ServerSentEvent(event=event.type, data=event)


@router.get("", response_model=list[MessageResponse])
async def list_messages(
    conversation_id: UUID,
    user_id: CurrentUserIdDep,
    service: ChatServiceDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    before: Annotated[int | None, Query(ge=1, le=2**63 - 1)] = None,
) -> Sequence[Message]:
    """Последние сообщения от старых к новым. Более ранние: before=<position>."""
    return await service.list_messages(
        user_id, conversation_id, limit=limit, before=before
    )
