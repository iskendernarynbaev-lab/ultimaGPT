from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.sse import EventSourceResponse, ServerSentEvent

from ultima_harness.agent.prompts import Attachment, to_prompt
from ultima_harness.dependencies import (
    AgentRunnerDep,
    CatalogDep,
    CurrentUserIdDep,
    KeyServiceDep,
    ModelFactoryDep,
)
from ultima_harness.llm.base import (
    AssistantMessage,
    LanguageModel,
    Message,
    UserMessage,
)
from ultima_harness.schemas.error import CodedErrorResponse
from ultima_harness.schemas.run import ChatMessage, RunRequest

router = APIRouter(prefix="/runs", tags=["runs"])


async def choose_model(
    payload: RunRequest,
    user_id: CurrentUserIdDep,
    catalog: CatalogDep,
    keys: KeyServiceDep,
    models: ModelFactoryDep,
) -> LanguageModel:
    """В зависимости, а не в эндпоинте: до начала потока ещё можно вернуть код ошибки."""
    config = catalog.get(payload.model)
    provider = config.key_provider
    api_key = await keys.get(user_id, provider) if provider else None
    return models.create(config, api_key)


@router.post(
    "",
    response_class=EventSourceResponse,
    responses={status.HTTP_409_CONFLICT: {"model": CodedErrorResponse}},
)
async def create_run(
    payload: RunRequest,
    model: Annotated[LanguageModel, Depends(choose_model)],
    runner: AgentRunnerDep,
) -> AsyncIterator[ServerSentEvent]:
    """Запустить агента и получать его события по мере появления (SSE)."""
    history = [_to_model_message(message) for message in payload.messages]
    async with aclosing(runner.run(model, history)) as events:
        async for event in events:
            yield ServerSentEvent(event=event.type, data=event)


def _to_model_message(message: ChatMessage) -> Message:
    if message.role == "user":
        files = [Attachment(file.name, file.content) for file in message.attachments]
        return UserMessage(to_prompt(message.content, files))
    return AssistantMessage(message.content)
