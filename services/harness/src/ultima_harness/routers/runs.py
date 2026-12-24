from collections.abc import AsyncIterator
from contextlib import aclosing

from fastapi import APIRouter
from fastapi.sse import EventSourceResponse, ServerSentEvent

from ultima_harness.dependencies import AgentRunnerDep
from ultima_harness.llm.base import AssistantMessage, Message, UserMessage
from ultima_harness.schemas.run import ChatMessage, RunRequest

router = APIRouter(prefix="/runs", tags=["runs"])


@router.post("", response_class=EventSourceResponse)
async def create_run(
    payload: RunRequest, runner: AgentRunnerDep
) -> AsyncIterator[ServerSentEvent]:
    """Запустить агента и получать его события по мере появления (SSE)."""
    history = [_to_model_message(message) for message in payload.messages]
    async with aclosing(runner.run(history)) as events:
        async for event in events:
            yield ServerSentEvent(event=event.type, data=event)


def _to_model_message(message: ChatMessage) -> Message:
    if message.role == "user":
        return UserMessage(message.content)
    return AssistantMessage(message.content)
