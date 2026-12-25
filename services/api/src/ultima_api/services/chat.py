import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterator, Generator, Sequence
from contextlib import aclosing, asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, Literal, cast
from uuid import UUID

import anyio
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ultima_api.exceptions import ConversationNotFoundError, ReplyInProgressError
from ultima_api.harness.client import HarnessClient, HarnessError, HistoryMessage
from ultima_api.harness.events import (
    HarnessEvent,
    RunFailed,
    RunFinished,
    TextDelta,
    ToolFinished,
    ToolStarted,
    Usage,
)
from ultima_api.models import Message, MessageRole, MessageStatus
from ultima_api.repositories.conversation import ConversationRepository
from ultima_api.repositories.message import MessageRepository

logger = logging.getLogger(__name__)

# Больше harness не принимает.
HISTORY_LIMIT = 200
SAVE_TIMEOUT_SECONDS = 10
# Запас сверх лимита запуска, после которого ответ точно никто не пишет.
ABANDONED_MARGIN = timedelta(minutes=1)


class ReplyStarted(BaseModel):
    """Первое событие: под этими id сообщения лежат в базе."""

    type: Literal["reply_started"] = "reply_started"
    user_message_id: UUID
    message_id: UUID


type ReplyEvent = ReplyStarted | HarnessEvent


@dataclass(slots=True)
class _Draft:
    """Ответ, который собирается из событий. Без итогового события он прерван."""

    started: ReplyStarted
    model: str
    history: list[HistoryMessage]
    status: MessageStatus = MessageStatus.CANCELLED
    content: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    stop_reason: str | None = None
    usage: Usage | None = None
    saved: bool = False
    _after_tool: bool = False

    def apply(self, event: HarnessEvent) -> None:
        match event:
            case TextDelta(text=text):
                # Текст до и после инструмента – разные реплики модели.
                if self._after_tool and self.content:
                    self.content += "\n\n"
                self._after_tool = False
                self.content += text
            case ToolStarted(tool_call_id=call_id, name=name, input=tool_input):
                self._after_tool = True
                self.tool_calls.append(
                    {
                        "id": call_id,
                        "name": name,
                        "input": tool_input,
                        "output": None,
                        "is_error": False,
                    }
                )
            case ToolFinished(tool_call_id=call_id, output=output, is_error=is_error):
                # С конца: некоторые серверы повторяют id в разных шагах.
                for call in reversed(self.tool_calls):
                    if call["id"] == call_id:
                        call.update(output=output, is_error=is_error)
                        break
            case RunFinished(stop_reason=stop_reason, usage=usage):
                self.status = MessageStatus.COMPLETED
                self.stop_reason = stop_reason
                self.usage = usage
            case RunFailed():
                self.status = MessageStatus.FAILED


class ChatService:
    """Сообщения диалога и ответы агента.

    Ответ может идти минуты, поэтому соединение с базой берётся только
    на время запросов, а не на весь ответ.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        harness: HarnessClient,
        run_timeout: timedelta,
    ) -> None:
        self._session_factory = session_factory
        self._harness = harness
        self._run_timeout = run_timeout
        self._active_replies = 0
        self._idle = asyncio.Event()
        self._idle.set()

    async def wait_for_replies(self) -> None:
        """Дождаться сохранения начатых ответов. Вызывать до закрытия базы."""
        try:
            async with asyncio.timeout(SAVE_TIMEOUT_SECONDS):
                await self._idle.wait()
        except TimeoutError:
            logger.warning("Shutdown left %s replies unsaved", self._active_replies)

    async def list_messages(
        self, user_id: UUID, conversation_id: UUID, *, limit: int, before: int | None
    ) -> Sequence[Message]:
        async with self._session_factory() as session:
            conversations = ConversationRepository(session)
            if await conversations.get(user_id, conversation_id) is None:
                raise ConversationNotFoundError(conversation_id)
            return await MessageRepository(session).list_latest(
                conversation_id, limit=limit, before=before
            )

    @asynccontextmanager
    async def reply(
        self,
        user_id: UUID,
        conversation_id: UUID,
        content: str,
        *,
        model: str,
        access_token: str,
    ) -> AsyncGenerator[AsyncIterator[ReplyEvent]]:
        """Сохранить вопрос и отдать события ответа.

        Выход из контекста завершает ответ в базе, даже если события дочитали
        не до конца: клиент мог отключиться в любой момент.
        """
        with self._track_reply():
            draft = await self._start(user_id, conversation_id, content, model)
            try:
                async with aclosing(self._events(draft, access_token)) as events:
                    yield events
            finally:
                if not draft.saved:
                    # shield: сохранить нужно и тогда, когда сам запрос отменён.
                    with anyio.move_on_after(SAVE_TIMEOUT_SECONDS, shield=True):
                        await self._save(draft)

    @contextmanager
    def _track_reply(self) -> Generator[None]:
        self._active_replies += 1
        self._idle.clear()
        try:
            yield
        finally:
            self._active_replies -= 1
            if not self._active_replies:
                self._idle.set()

    async def _start(
        self, user_id: UUID, conversation_id: UUID, content: str, model: str
    ) -> _Draft:
        async with self._session_factory() as session:
            messages = MessageRepository(session)
            # Блокировка строки: два вопроса в один диалог пройдут по очереди.
            conversation = await ConversationRepository(session).get(
                user_id, conversation_id, for_update=True
            )
            if conversation is None:
                raise ConversationNotFoundError(conversation_id)
            await messages.fail_abandoned(
                conversation_id, age=self._run_timeout + ABANDONED_MARGIN
            )
            if await messages.has_running(conversation_id):
                raise ReplyInProgressError(conversation_id)

            question = Message(
                conversation_id=conversation_id,
                role=MessageRole.USER,
                status=MessageStatus.COMPLETED,
                content=content,
            )
            await messages.add(question)
            history = _to_history(
                await messages.list_latest(conversation_id, limit=HISTORY_LIMIT)
            )
            answer = Message(
                conversation_id=conversation_id,
                role=MessageRole.ASSISTANT,
                status=MessageStatus.RUNNING,
                content="",
                model=model,
            )
            await messages.add(answer)
            await session.commit()
        started = ReplyStarted(user_message_id=question.id, message_id=answer.id)
        return _Draft(started, model, history)

    async def _events(
        self, draft: _Draft, access_token: str
    ) -> AsyncGenerator[ReplyEvent]:
        yield draft.started
        deadline = asyncio.get_running_loop().time() + self._run_timeout.total_seconds()
        final: RunFinished | RunFailed | None = None
        try:
            async with aclosing(
                self._harness.run(draft.model, draft.history, access_token)
            ) as events:
                while final is None:
                    # Лимит на ожидание события, а не на весь цикл: внутри
                    # asyncio.timeout нельзя делать yield.
                    async with asyncio.timeout_at(deadline):
                        event = await anext(events)
                    draft.apply(event)
                    if isinstance(event, RunFinished | RunFailed):
                        final = event
                    else:
                        yield event
        except (HarnessError, TimeoutError):
            logger.exception("Reply %s failed", draft.started.message_id)
            final = RunFailed(
                code="unavailable",
                message="Assistant is unavailable, try again later",
            )
            draft.apply(final)
        # Сначала база, потом событие: увидев его, клиент может сразу читать историю.
        await self._save(draft)
        yield final

    async def _save(self, draft: _Draft) -> None:
        usage = draft.usage.model_dump() if draft.usage else {}
        async with self._session_factory() as session:
            finished = await MessageRepository(session).finish(
                draft.started.message_id,
                status=draft.status,
                content=_without_nul(draft.content),
                tool_calls=_without_nul(draft.tool_calls),
                stop_reason=draft.stop_reason,
                **usage,
            )
            await session.commit()
        draft.saved = True
        if finished:
            logger.info("Reply %s: %s", draft.started.message_id, draft.status)
        else:
            logger.warning(
                "Reply %s is already finished or deleted", draft.started.message_id
            )


def _to_history(messages: Sequence[Message]) -> list[HistoryMessage]:
    """История для модели: без пустых ответов и начиная с вопроса."""
    history: list[HistoryMessage] = []
    for message in messages:
        if not message.content.strip():
            continue
        if message.role == MessageRole.USER:
            history.append({"role": "user", "content": message.content})
        elif history:
            history.append({"role": "assistant", "content": message.content})
    return history


def _without_nul(value: Any) -> Any:
    """Убрать символы NUL: Postgres не хранит их ни в text, ни в jsonb."""
    if isinstance(value, str):
        return value.replace("\0", "")
    if isinstance(value, list):
        return [_without_nul(item) for item in cast("list[Any]", value)]
    if isinstance(value, dict):
        items = cast("dict[str, Any]", value).items()
        return {_without_nul(key): _without_nul(item) for key, item in items}
    return value
