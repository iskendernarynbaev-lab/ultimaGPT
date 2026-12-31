"""То, что не видно через TestClient: он не умеет отключаться посреди ответа."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fake_harness import FakeHarness, finished, text
from fake_storage import FakeStorage
from fastapi.testclient import TestClient
from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ultima_api.config import load_database_settings
from ultima_api.db.session import create_engine, create_session_factory
from ultima_api.exceptions import ReplyInProgressError
from ultima_api.harness.client import AgentProfile, HarnessClient, HistoryMessage
from ultima_api.harness.events import (
    ApprovalRequested,
    HarnessEvent,
    RunFailed,
    RunFinished,
    TextDelta,
    ToolStarted,
    Usage,
)
from ultima_api.main import create_app
from ultima_api.models import Conversation, Message, MessageStatus
from ultima_api.services import chat as chat_module
from ultima_api.services.chat import ChatService, Question, ReplyEvent

pytestmark = pytest.mark.usefixtures("migrated_database")

USER = uuid4()
MINUTE = timedelta(minutes=1)


class HangingHarness(HarnessClient):
    """Присылает начало ответа и замолкает."""

    def __init__(self) -> None:
        self.closed = False

    async def run(
        self,
        model: str,
        history: Sequence[HistoryMessage],
        access_token: str,
        agent: AgentProfile | None = None,
    ) -> AsyncGenerator[HarnessEvent]:
        try:
            yield TextDelta(text="Нача")
            await asyncio.sleep(60)
        finally:
            self.closed = True


class AskingHarness(HarnessClient):
    """Спрашивает согласия и ждёт ответа дольше, чем длится сам ответ."""

    def __init__(self, wait_seconds: float) -> None:
        self._wait_seconds = wait_seconds

    async def run(
        self,
        model: str,
        history: Sequence[HistoryMessage],
        access_token: str,
        agent: AgentProfile | None = None,
    ) -> AsyncGenerator[HarnessEvent]:
        yield ToolStarted(tool_call_id="1", name="edit_file", input={})
        yield ApprovalRequested(approval_id=uuid4(), tool_call_id="1", preview="+a")
        await asyncio.sleep(self._wait_seconds)
        usage = Usage(
            input_tokens=1, output_tokens=1, cache_read_tokens=0, cache_write_tokens=0
        )
        yield RunFinished(stop_reason="end_turn", usage=usage)


@asynccontextmanager
async def _conversation() -> AsyncGenerator[
    tuple[async_sessionmaker[AsyncSession], UUID]
]:
    engine = create_engine(load_database_settings().url)
    sessions = create_session_factory(engine)
    async with sessions() as session:
        conversation = Conversation(user_id=USER, title="Тест")
        session.add(conversation)
        await session.commit()
    try:
        yield sessions, conversation.id
    finally:
        await engine.dispose()


def _run(
    scenario: Callable[[async_sessionmaker[AsyncSession], UUID], Awaitable[None]],
) -> None:
    async def main() -> None:
        async with _conversation() as (sessions, conversation_id):
            await scenario(sessions, conversation_id)

    asyncio.run(main())


def _reply(
    service: ChatService, conversation_id: UUID
) -> AbstractAsyncContextManager[AsyncIterator[ReplyEvent]]:
    return service.reply(
        USER, conversation_id, Question("Привет", "qwen"), access_token=str(USER)
    )


async def _last(service: ChatService, conversation_id: UUID) -> Message:
    messages = await service.list_messages(USER, conversation_id, limit=1, before=None)
    return messages[0]


def test_disconnected_client_stops_run_and_keeps_partial_answer() -> None:
    async def scenario(
        sessions: async_sessionmaker[AsyncSession], conversation_id: UUID
    ) -> None:
        harness = HangingHarness()
        service = ChatService(sessions, harness, FakeStorage(), MINUTE)

        async with _reply(service, conversation_id) as events:
            await anext(events)
            await anext(events)

        answer = await _last(service, conversation_id)
        assert harness.closed
        assert (answer.status, answer.content) == (MessageStatus.CANCELLED, "Нача")

    _run(scenario)


def test_cancelled_request_still_saves_answer() -> None:
    async def scenario(
        sessions: async_sessionmaker[AsyncSession], conversation_id: UUID
    ) -> None:
        service = ChatService(sessions, HangingHarness(), FakeStorage(), MINUTE)
        waiting = asyncio.Event()

        async def request() -> None:
            async with _reply(service, conversation_id) as events:
                async for event in events:
                    if isinstance(event, TextDelta):
                        waiting.set()

        task = asyncio.create_task(request())
        await waiting.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        answer = await _last(service, conversation_id)
        assert (answer.status, answer.content) == (MessageStatus.CANCELLED, "Нача")

    _run(scenario)


def test_shutdown_waits_until_cancelled_reply_is_saved() -> None:
    """При остановке uvicorn отменяет запрос, но сам его завершения не ждёт."""

    async def scenario(
        sessions: async_sessionmaker[AsyncSession], conversation_id: UUID
    ) -> None:
        service = ChatService(sessions, HangingHarness(), FakeStorage(), MINUTE)
        waiting = asyncio.Event()

        async def request() -> None:
            async with _reply(service, conversation_id) as events:
                async for event in events:
                    if isinstance(event, TextDelta):
                        waiting.set()

        task = asyncio.create_task(request())
        await waiting.wait()
        task.cancel()
        await service.wait_for_replies()

        answer = await _last(service, conversation_id)
        assert (answer.status, answer.content) == (MessageStatus.CANCELLED, "Нача")
        with pytest.raises(asyncio.CancelledError):
            await task

    _run(scenario)


def test_reply_abandoned_before_first_event_is_finished() -> None:
    async def scenario(
        sessions: async_sessionmaker[AsyncSession], conversation_id: UUID
    ) -> None:
        service = ChatService(sessions, HangingHarness(), FakeStorage(), MINUTE)

        async with _reply(service, conversation_id):
            pass

        answer = await _last(service, conversation_id)
        assert answer.status is MessageStatus.CANCELLED

    _run(scenario)


def test_hanging_run_fails_after_timeout() -> None:
    async def scenario(
        sessions: async_sessionmaker[AsyncSession], conversation_id: UUID
    ) -> None:
        harness = HangingHarness()
        service = ChatService(
            sessions, harness, FakeStorage(), timedelta(milliseconds=50)
        )

        async with _reply(service, conversation_id) as stream:
            events = [event async for event in stream]

        assert isinstance(events[-1], RunFailed)
        assert harness.closed
        answer = await _last(service, conversation_id)
        assert (answer.status, answer.content) == (MessageStatus.FAILED, "Нача")

    _run(scenario)


@pytest.mark.parametrize(
    ("limit", "status"),
    [
        (timedelta(minutes=1), MessageStatus.COMPLETED),
        (timedelta(milliseconds=50), MessageStatus.FAILED),
    ],
    ids=["within-limit", "over-limit"],
)
def test_waiting_for_approval_does_not_spend_time_of_reply(
    monkeypatch: pytest.MonkeyPatch, limit: timedelta, status: MessageStatus
) -> None:
    monkeypatch.setattr(chat_module, "APPROVALS_LIMIT", limit)

    async def scenario(
        sessions: async_sessionmaker[AsyncSession], conversation_id: UUID
    ) -> None:
        service = ChatService(
            sessions, AskingHarness(0.8), FakeStorage(), timedelta(milliseconds=300)
        )

        async with _reply(service, conversation_id) as stream:
            async for _ in stream:
                pass

        answer = await _last(service, conversation_id)
        assert answer.status is status
        # Изменение остаётся в истории: видно, о чём спрашивали.
        assert answer.tool_calls[0]["preview"] == "+a"

    _run(scenario)


def test_second_question_waits_for_first_answer() -> None:
    async def scenario(
        sessions: async_sessionmaker[AsyncSession], conversation_id: UUID
    ) -> None:
        service = ChatService(sessions, HangingHarness(), FakeStorage(), MINUTE)

        async def ask() -> bool:
            try:
                async with _reply(service, conversation_id):
                    await asyncio.sleep(0.5)
            except ReplyInProgressError:
                return False
            return True

        # Одновременно, чтобы проверить гонку, а не только готовое состояние.
        accepted = await asyncio.gather(*(ask() for _ in range(4)))

        assert sorted(accepted) == [False, False, False, True]
        messages = await service.list_messages(
            USER, conversation_id, limit=10, before=None
        )
        assert len(messages) == 2

    _run(scenario)


def test_reply_left_by_crashed_service_does_not_block_conversation() -> None:
    async def scenario(
        sessions: async_sessionmaker[AsyncSession], conversation_id: UUID
    ) -> None:
        async with sessions() as session:
            session.add(
                Message(
                    conversation_id=conversation_id,
                    role="assistant",
                    status=MessageStatus.RUNNING,
                    content="",
                )
            )
            await session.flush()
            await session.execute(
                update(Message).values(created_at=func.now() - timedelta(hours=1))
            )
            await session.commit()
        harness = FakeHarness()
        harness.will_stream(text("Да"), finished())
        service = ChatService(sessions, harness.client(), FakeStorage(), MINUTE)

        async with _reply(service, conversation_id) as events:
            async for _ in events:
                pass

        messages = await service.list_messages(
            USER, conversation_id, limit=10, before=None
        )
        assert [message.status for message in messages] == [
            MessageStatus.FAILED,
            MessageStatus.COMPLETED,
            MessageStatus.COMPLETED,
        ]

    _run(scenario)


def test_busy_conversation_returns_409(
    authorize: Callable[[UUID], dict[str, str]],
) -> None:
    async def scenario(
        sessions: async_sessionmaker[AsyncSession], conversation_id: UUID
    ) -> None:
        def ask_over_http() -> int:
            with TestClient(create_app(), headers=authorize(USER)) as client:
                return client.post(
                    f"/conversations/{conversation_id}/messages",
                    json={"content": "Привет", "model": "qwen"},
                ).status_code

        service = ChatService(sessions, HangingHarness(), FakeStorage(), MINUTE)
        async with _reply(service, conversation_id):
            assert await asyncio.to_thread(ask_over_http) == 409

    _run(scenario)
